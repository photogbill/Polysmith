# Build P · A person passes

One build, cut from `docs\BUILD_PLAN.md` on 2026-12-13 after builds F, R and S were read against their own Done notes
and the newest engine runs of every lane. Build F made every part exist. Build R made the gate tell the truth and
brought every lane nearer. This build is **everything that is still open**, in one place, in the order that ends with
one principal person passing the Person set, a spoken and a sung line on that person, and Polysmith released.

Nothing here is new ambition. Every item below is either a "Done when" that is not met, a line under "Not built" or
"Not run" in a Done note, a fault a session found in another session's file, or a piece of a phase that was never
started. Where an item was written in an older build file, that file's wording still holds and this one points at it.

## Where each lane stands

| Lane | State on 2026-12-13 | Still open |
|---|---|---|
| The object lane (Phase 5) | Done when met; every thing set passes | nothing on the critical path |
| The gate (R0) | built and drawing every set through one scene | a few measures the lanes found missing (P0) |
| Head, first template | 10 fails, down from 29; shape, proportions, iris colour and the eye band pass; outline 90% | hard colour steps on the sides, one eye's white, nostrils, the shut-lip shape, the head on its body |
| Head, second template | shards and teeth mended; softer and nearer the portrait | the eye region is wrong in the fit itself (a skin dome, eyes nearly shut, irises apart) |
| Body and hands | hair flaps gone, holes closed, squat and sit grounded, hands one tone | the collar reads as a shelf, the chest is faceted, the remesh loses its weights, no cuff, the body from the start picture is not rigged or joined |
| Hair | all four subjects better than the old route | none passes the Hair set; no continuous crown; heads under three of them have no skin |
| Skin | no black, no clipped white, make-up and bare both drawn | the ear's red lines, face to hand 9.2 apart, five hard edges on the head's sheet, make-up paler than the portrait, the sides, three more subjects, compressed pictures |
| Performance (Phase 6) | built on the processor; a sung line drives 28 shapes | never passed in the engine; no spoken line shown; the film paths not run; body rotations not fitted to the shared layout |
| The whole person (R5) | the Person set drew once | not started as a block |
| The Studio route (build S) | planned | no code yet |
| The window and release (Phase 7) | built | five small edits waiting, no page for Performance, the release's own "Done when" |
| The repository | five commits; everything since Phase 2 is in the working tree | the owner's push |

## Rules for this build

The rules of builds F, R and S stand: a public repository (no person, no game, no computer's paths in code, comments,
docs, logs or test data), no commit and no push by a session, nothing deleted (what is replaced is moved), no PyTorch
in Polysmith's own environment, quick tests only, every .bat whole, logging, ledger before code, small additions to
shared files, no block built blind, known-bad stills kept as fixtures, a fault fixed at its source before it is mended
downstream. Added, each from a fault that build R's sessions met:

- **A stage is named, never "the newest".** A session that builds on another lane's asset (skin on a head, hair on a
  head, a person on all three) names the stage it takes and writes that name in its own stage's record. A chain that
  is still running is waited for. (A skin asset was made from a head that had only just been fitted; a head changed
  under the hair between two hair runs.)
- **No edit while your own jobs wait.** A session does not save a source file while a job it queued is waiting or
  running. The worker's hand-over is the safety net, not the plan.
- **One session owns a shared file at a time.** `polysmith\gate.py`, `jobs.py`, `log.py`, `ops.py`, `store.py`,
  `polysmith\look\` and `polysmith\export_kits\` belong to P0's session while P0 is open. After P0, a lane that needs
  a change there makes it small, says it in its Done note, and checks the file's modified time before saving.
- **A number that passes a wrong still is fixed in the same block.** The lane that sees it writes the missing
  measure, with the wrong still cropped into `tests\fixtures\look\` as its fixture.
- **Each block ends with its Done note** under its own heading at the foot of this file and one line under the phase
  it touches in `docs\BUILD_PLAN.md`, its lane's page in `docs\` made true, its additions to `COMMIT_MESSAGE.txt`, and
  then it stops. It does not start the next block.
- **Three tries, then a ruling.** Where a fault has been tried three times without ending (the second template's
  eyes, the ear's lines), the fourth pass begins by writing down why the first three failed and what is different
  this time. If that pass fails too, the block writes its verdict and what the lane does without it, and stops.

**Needs:** builds F, R as built; the four subjects in `local\`; Polysmith's connector on the owner's computer.
**Read first, every block:** this file; `docs\BUILD_REFINE.md`; the Done notes under "Build R" in section 12 of
`docs\BUILD_PLAN.md`; `docs\GATE.md`; the newest contact sheets in `local\run\review_20261213\`.

## Before any block: the owner's push

The working tree holds Phases 3, 4, 6, 7 and 8 and builds F and R, none of it committed. Before P0 starts, on a
quiet tree: `python tools\sweep.py` (its findings are P0.9's; a finding in a tracked file is fixed first), then the
owner's `push.bat` with the `COMMIT_MESSAGE.txt` as it stands. Every block after that adds to a fresh
`COMMIT_MESSAGE.txt`, and the owner pushes after each block's Done note.

---

## Block P0 · The ground under the lanes

Small things, each of which would otherwise be met by three sessions at once. One session, first, alone.

**Folders:** `polysmith\look\`, `polysmith\gate.py`, `polysmith\store.py`, `polysmith\ops_window.py` (new),
`polysmith\things_more.py`, `polysmith\licences.py`, `polysmith\licences.json`, `polysmith\export_kits\godot\`,
`gate\`, `tools\`, `tests\`, `docs\GATE.md`, `docs\KIT.md`.
**Read:** the R0 note under "Build F" in section 12 ("Faults seen in others' files", "For the lane sessions"); the
"Faults" paragraphs of the R1, R2, R3 and R4 Done notes; Phase 7's Done note ("Waits for the test run to finish").

- **P0.1, the five edits Phase 7 left waiting** (written out in Phase 7's Done note and in the owner's notes for
  it): `polysmith\ops_window.py` so the connector and the command line load the window's operations;
  `generate.model` sends a brought workflow when one is in use; `licences.check` reads a brought workflow's state;
  the three ledger entries for what `rig_install.bat` installs (one to be read again at its source); the sample path
  in `tests\test_phase1.py` made neutral. A quick test after each.
- **P0.2, the kit's skin and its light.** `polysmith_person.gd` sets the skin shader's `transmittance_depth` from
  the file's own scale (it is never set today). The light through thin skin is computed in the kit's shader from
  the thin picture and the light's direction, not read from the shadow map, so a backlit ear has no bands or edge
  lines (R2.4; P5.1 judges it). `look.parity` afterwards: the gate's project and the kit's still draw one picture.
- **P0.3, the kit's hair casts the gate's shadows.** The kit's hair shader and `polysmith_person.gd` give the strips
  the same shadow twin (the hard cut-out) and the same light blur the Hair set uses, so a game sees what the gate
  judged.
- **P0.4, the Head set on the shared scene.** If the Head set still draws through its own scene, it moves onto
  `polysmith_look_scene.gd` (its old scene moved, not deleted), and the parity test's front still falls from 27.4 to
  under 2. `polysmith\head\look_head.py`'s own clipped-white measure gives way to `picture.check`, and
  `tests\test_look_head.py` gets a script runner (`tests\_quick.py`) so the finish test really runs it.
- **P0.5, measures the lanes found missing,** each with its fixture:
  the outline and the proportions of a face measured on a flat, unlit still (they moved from 0.93 to 0.77 with the
  light); the collar's bulge and thickness along the line from the neck to the rim, beside the rim number that passes
  a shelf; `texels.unpainted` counting near white on skin, not only the exact fill colour; the backs of lit hands
  under the Hands set's key (the preset's, not the hands'); the teeth's row measured in the file against the lips'
  line. The lanes' own R0 measures (`look_head.py`, `look_body.py`, `hair\reads.py`, `look_skin.py`) stay where they
  are; what two lanes both need is lifted into `polysmith\look\`.
- **P0.6, one clock.** `store.now()` stamps by `log.local_now()`.
- **P0.7, the review sheets say what they show.** `tools\review_sheet.py` names each sheet from the asset it drew
  (two subjects' hair sheets carried each other's names).
- **P0.8, what the two-worker window left.** The stage folders made while two workers ran side by side are listed,
  checked against the assets' records, and those no record names are moved to `local\_moved\` with a line each.
- **P0.9, the sweep reads clean.** Every finding of `tools\sweep.py` in a tracked file is made neutral (the plan,
  the skin and start-picture pages, `hair\cards.py`, `ops_skin.py`, `skin\common.py`, `web\`), the test fixture that
  is an attribution line on purpose is said so in the sweep's own allow list.
- **P0.10, pictures compressed for the engine.** A texture encoder for the delivered person (candidates to read,
  ledger first: KTX-Software, Basis Universal), fetched by `fetch.bat` into `local\`, called as a program, never
  installed outside `local\`. `skin.pack` and `person.deliver` write the compressed pictures beside the plain ones
  and `skin.weigh` weighs what the card holds from the real files. If no licence reads clean, the pictures stay
  plain, the page says so, and the budget is still judged as the card holds them.

**Done when:** the connector lists the window's operations; `look.parity` holds for the head, skin and hair of one
packed person; each new measure fails its fixture and passes the kit's best still; the sweep prints no finding in a
tracked file; the quick tests pass.

## Block P1 · The head is the portrait (first template)

**Folders:** `polysmith\head\`, `polysmith\ops_head.py`, `gate\head_sets\`, `gate\gate_head.gd`, `tests\`,
`docs\HEAD.md`.
**Read:** the R1 Done note with its second and third passes; `docs\HEAD.md`; the newest Head runs of the first
subject and their `parts\` stills.

- **P1.1, the sides.** The hard colour steps on the three-quarters and profile are the portrait's hair edge laid on
  the face's sides. The portrait's weight is cut by a skin mask before the bake (the colour model's; the decided
  cut-out when P6 is there), and the sides take their colour from `head.views`' own pictures where those see the
  surface better than the portrait does. R0.6 on the sheet is the judge.
- **P1.2, the eyes.** The left eye shows white on 34% of its opening. The lids are fitted to the portrait's eye
  contour after the ball is seated, the iris sized to fill the portrait's share of the opening, each ball aimed
  from the still (R0.5). The forehead's colour in the eyes' close-up is brought to the front still's.
- **P1.3, the nose.** The nostrils read dark and open, and a dark spot sits beside one wing that stayed when the
  nostril shade was narrowed: the nose base's blend edge is drawn alone (the `parts\` stills and the sheet), the pit
  found in the geometry or the bake, and closed there. Both get a number (P0.5's way: a fixture first).
- **P1.4, the lips.** The shut-lip shape smears the lips dark and swollen and the lower lip's edge is ragged: the
  lips' colour keeps one source across the inner line on every mouth shape, and the shut-lip shapes are checked
  against the fitted head's own lip line, not the template's.
- **P1.5, the head on its body.** Head 0.148 of stature against 0.145, the eye line low, the collar: with P3.2's
  join. The head's side of it (scale, the eye line's height over the collar) is settled here and handed to P3 as
  numbers in the head's stage.
- **P1.6, said to the others.** When the head's shape has stopped moving, the session writes the stage's name as
  **the head to build on** in its Done note. P4 re-cuts hair and P5 makes skin from that stage and no other.

**Done when:** the first subject's head on the first template passes R0.2 to R0.6 in the engine, the session has
read front, both three-quarters, profile, eyes close, smile and the shut-lip shape beside the portrait and written
what it saw, and only then the owner's look is asked for.

## Block P2 · The second template's eyes

Off the critical path: P8 does not wait for it. It matters because crowds (P8.6) vary their heads by this
template's own controls, and because the plan judges two templates side by side.

**Folders:** `polysmith\head\template_mh.py`, `polysmith\head\fit*.py` (the second template's branch only),
`tests\`, `docs\HEAD.md`.
**Read:** the R1 Done note's three passes on the second template; the `91_head_fit` clay stills.

- **P2.1, why three passes failed, written first** (the rule above): the fault is in the fit, before any colour. The
  template has no identity shapes, so a large free wrap moves its lids and the skin round its eyes as loose surface.
- **P2.2, a small set of made identity shapes for the eye region** (opening width and height, the lid's arc, the
  brow ridge's depth, the eye's set), built from the template's own controls where it has them, solved against the
  portrait's eye contour with the ball already seated; the wrap is then held to a few millimetres round the eyes,
  as it is on the first template.
- **P2.3, at rest the eyes are open.** The lid gap at rest against the portrait's; both blinks close; the two irises
  within R0.5's limit of each other.
- **P2.4, the verdict, side by side,** on one portrait: which template a principal head is made on by default, and
  which is used for crowds, written in `docs\HEAD.md`.

**Done when:** the first subject's head on the second template passes the eye measures (R0.5, the lid gap at rest,
both blinks) and the verdict is written; or, after the one pass the rule allows, the verdict says the second
template is for crowd and named tiers only and what a close-up would still need.

## Block P3 · The body, its shoulders and hands

**Folders:** `polysmith\body\`, `polysmith\hands\`, `polysmith\ops_body*.py`, `blender\body_*.py`, `gate\body_sets\`,
`tests\`, `docs\BODY.md`, `docs\START_PICTURE.md`.
**Read:** the R3 Done note; the skin lane's note on `skin.body` (fixed at its source in R2); the newest Body and
Hands runs.

- **P3.1, the body from the start picture, all the way.** The body generated from the made start picture is sized,
  tidied, rigged and given its motions by the same chain the first body went through (the rigging ComfyUI must be up:
  the doctor says, and `rig_install.bat` is the way to one). The start picture's two faults are checked before it is
  used: hair up means a bun and not a tail down the neck, arms away from the sides means away; a picture that fails
  the check is made again, and what the edit changed that was not asked for (hair colour, a dropped accessory) is
  compared against the character's own picture and said.
- **P3.2, the join at the neck, ring to ring** at mid neck on that body, the shoulders the body's own, with P1.5's
  numbers. The fallback collar stays for bodies that arrive otherwise, and is fitted to the shoulders' own surface
  (the body under the yoke reconstructed from the shoulders round it), not laid on as a tube: P0.5's bulge and
  thickness number judges it, the ruff when the arms come forward and the pale texel on its back with it.
- **P3.3, the surface.** The chest reads crumpled and faceted (48% against 35%). The default route (normals and
  Taubin smoothing) is tuned on the chest and armpits first. The remesh route keeps its weights: after a remesh the
  skeleton's weights are carried from the body as it was by match and fill, and the stretch in the poses is judged
  before the engine draws it; until it passes it stays off by default and says why.
- **P3.4, the cuff.** A clean ring at each wrist under the sleeve's edge: no skin-coloured band, no ragged sleeve.
- **P3.5, the hands.** The pale wedge across one palm's finger base is filled from the hand's own skin; the recipe
  is run again with the fixed `skin.body`, and `hands.paint` keeps only what is still its own (the graft's unpainted
  texels).
- **P3.6, what the others saw.** The pale disc on the chest under the collar in the skin lane's `neck_join` still.
  The empties Blender's import leaves named after every mesh are not written into delivered files.

**Done when:** the first subject's body passes the Body and Hands sets with every R0 number and P0.5's collar
number, on the body from the start picture, and the session has read the shoulders, collar from four sides, chest,
armpit, cuff and both palms.

## Block P4 · Hair

**Folders:** `polysmith\hair\`, `polysmith\ops_hair.py`, `blender\hair_*.py`, `gate\hair_sets\`, `hair_steps.bat`,
`tests\`, `docs\HAIR.md`.
**Read:** the R4 Done note with all its continuations; `docs\HAIR.md`; the newest Hair run of each subject and
`local\run\review_20261213\hair_r4_finish.jpg`.

- **P4.1, the scalp from a fitted hairline.** The scalp's edge (temples, nape, round the ears) comes from the fitted
  head's own hairline region moved to the portrait's hairline, not from colour. This is the source of the first
  subject's bare temples, the cap over the braided subject's ears and the wavy subject's missing wedge.
- **P4.2, a continuous crown (R4.3).** Fewer, wider strips nearest the scalp, laid flat along the flow as one
  surface over the crown, the groom's strips over them; the parting a line taken from a mark when one is given, from
  the flow when not. F3's parting seam is looked for in the engine's crown still and closed if it is there.
- **P4.3, each subject's own fails.** First: the temples (front bare 0.27 against 0.25) and the crown's colour seam.
  Braided: the cap draws 0.57 of the top-front outline (more strips along the pull-back while the overdraw allows,
  the cap held inside the strips' outline), overdraw 23. Wavy: the crown step (64 mm) and the clump at the jaw (a
  rule that took it away took the swept lock too: the clump is found by its own shape, strips that knot back on
  themselves, not by angle alone). Curl: the crown 31 against 30, the wound strips reading as ribbons from behind,
  the striped shadows across the face, the outline against the portrait 0.65; its tiles cut again at the lighter
  settings and timed.
- **P4.4, the heads under the hair (R4.5).** The braided, wavy and curl subjects' heads go through the head and skin
  chain as P1 and P5 leave it, so hair is judged on a face and not on a flat tone. Every subject's hair is cut again
  on **the head to build on** (P1.6): the fuller cheeks moved the frame the old shells were made on.
- **P4.5, the overdraw said honestly.** What each hair needs as built is measured in the engine (frame time on the
  hairline close-up, not only layers), and the principal tier's limit is set from that with the owner (a ruling
  below).
- **P4.6, strands read from a picture (R4.6).** The research step as build R wrote it: ledger first, built only if a
  licence reads clean or the method can be written here from the paper. It does not hold up P4.1 to P4.5.

**Done when:** all four subjects pass the Hair set with R0.7's numbers in the engine, each on a head with skin, and
the session has read front, profile, back, crown and hairline of each beside its portrait.

## Block P5 · Skin

After P1.6. **Folders:** `polysmith\skin\`, `polysmith\ops_skin*.py`, `gate\skin_sets\`, `tests\`, `docs\SKIN.md`.
**Read:** the R2 Done note; Phase 8's builds 8b to 8e in section 12; `docs\SKIN.md`.

- **P5.1, the ear** judged after P0.2: the red lines' share under 0.5% on the backlit still, the ear filled.
- **P5.2, one tone, drawn on the right figure.** The Skin set draws the person P3 leaves (retoned by the fixed
  `skin.body`), named by stage. Face to hand under one light within 6.
- **P5.3, the head's sheet.** The five hard edges left (21 to 50 mm: the base's lid and mouth-corner patches) are
  closed in the base, not painted over.
- **P5.4, the make-up reaches the portrait.** The lid shadow's depth and smoke against the portrait's, the lips
  within 14, the brows' weight and colour (the brow is the base's: the made-up layer gains a brow pass). The hard
  darker patch on one upper lid is the base under it (P5.3).
- **P5.5, the bare face** has lips of their own colour (K11's bare: the lips' own pigment kept when make-up is
  `none`).
- **P5.6, the sides (K9, `skin.sides`).** The unseen parts of the sheet filled from `head.views`' three-quarters and
  profile through the card lock, the better of that and the rule kept, judged by R0.6 and read on the profile.
- **P5.7, every tone, every age (K20).** Three more subjects through the head and skin chain before the lane is
  called done: a dark skin, an older face, a bearded face. Their portraits are the owner's to choose (a ruling
  below); each one's faults are written as findings, and what the pigment split or the make-up read gets wrong on
  them is fixed here.
- **P5.8, skin read by a skin model (build S, block S3)** when the Studio has its `skin` command, as
  `docs\BUILD_STUDIO.md` writes it. Until then it waits and holds nothing up.

**Done when (Phase 8's):** one principal person passes the Skin set at both levels with head, neck, hands and body
as one skin, made-up and bare from one bake, the stills read beside the portrait; and the three further subjects
have been through the lane with what was seen written down.

## Block P6 · A photo editor's tools, when one is there (build S, blocks S1 and S2)

As `docs\BUILD_STUDIO.md` writes them, unchanged, with one difference: the lanes it could only offer to (S2.5) are
no longer open in other sessions' hands once P1 and P3 have ended, so the hair-free, background-free weight for the
head's bake (P1.1) and the hair region for the body lane are wired, each behind its switch, with the rule as the
other route. It can be built beside P1, P3 and P4 if it keeps to new files and leaves the switches in its Done note
for those sessions.

**Done when:** build S's own, for S1 and S2; with the Studio absent every number is what it was.

## Block P7 · Performance in the engine (Phase 6)

After P1.4. **Folders:** `polysmith\perform\`, `polysmith\ops_perform.py`, `gate\gate_perform.gd`,
`gate\perform_sets\`, `polysmith\web\` (one page), `tests\`, `docs\PERFORM.md`.
**Read:** Phase 6's note; build F's block D; the R0 note's rulings on the jaw and the teeth.

- **P7.1, the set passes as pictures.** The Performance set drawn again now that the skin draws (it was 98% black
  before R2's fix), every mark judged by R0.2.
- **P7.2, the jaw and the teeth.** The open vowels' wedge (11.5 and 14 degrees against 9) brought inside the limit
  on the fitted head, a symmetric shape staying symmetric; the teeth's row judged by P0.5's file-side measure.
- **P7.3, a spoken line and a sung line,** each driving the head in the engine, the film read frame by frame at its
  marks. The pronouncing dictionary's ledger entry is read; if it reads clean it is used, and the rules stay as the
  other route.
- **P7.4, the film paths run for real:** a face, fingers and a body from a short clip through `perform.face`,
  `perform.fingers` and `perform.body`, on a clip the owner supplies or one drawn by Polysmith itself as the test.
- **P7.5, D5:** a body's rotations from a clip fitted onto the shared bone layout, so a filmed motion plays on any
  person.
- **P7.6, the window's page for Performance** (Phase 7 built none): a line's text or sound in, its marks, the film.

**Done when (Phase 6's):** a sung line and a spoken line each drive a head made in Phase 2 in the game engine, the
set passes, and the session has read the film at every mark.

## Block P8 · Together

Last of the building. **Folders:** `polysmith\ops_person*.py`, `gate\gate_person.gd`, `gate\person_sets\`,
`tools\finish_test.py`, `tools\finish_ops.py`, `docs\`.
**Read:** build R's block R5; build F's blocks G and H; every block's Done note at the foot of this file.

- **P8.1, the Person set passes** on the first subject: the whole figure with its hair, under `kit` and under a
  game's light, every lane's numbers on the joined file, the hand beside the face among its stills, the profile's
  dark patch behind the ear gone.
- **P8.2, the performance on the person:** the sung and the spoken line on the joined figure, the walk and the head
  turn with its hair.
- **P8.3, delivered inside the budget:** `person.deliver` with compressed pictures (P0.10), weighed as the card
  holds them against the 256 MB ruling; the newest finished hair, skin and head named by stage.
- **P8.4, `finish_test.bat` on a quiet tree,** the owner's run, with R0.1 saying the tree did not move; then
  `test_all.bat`. What fails is fixed by the lane it belongs to and the run made again.
- **P8.5, the cast sheet (H4)** once two people exist: several finished people side by side under one light at one
  scale.
- **P8.6, crowds and costumes in the engine (build F's H2, H3).** Both run on the processor only so far:
  `recipe.person_crowd` and `costume.new`, `costume.wear` are drawn by the engine and judged. The patent recorded
  beside the costume route in the ledger is read and its look written before the route is called ready for
  commercial use.
- **P8.7, the books:** Done notes, every page in `docs\` true, the ledger, `README.md` added to, `CHANGELOG.md`,
  `COMMIT_MESSAGE.txt`.

**Done when (the plan's section 5.4):** the first subject passes the Person set with no hand edit at both levels,
and the owner's look says the face holds in a close-up.

## Block P9 · Release (Phase 7's "Done when"), and the forge

Most of this is the owner's to arrange; the session's part is making each step one double-click and fixing what the
step shows.

- **P9.1, the window on Windows:** `polysmith.bat` run and walked through section by section.
- **P9.2, `rig_install.bat` for real** (long downloads), then one body rigged through it.
- **P9.3, a computer that has never seen the forge,** with a stock ComfyUI on its default address: from a download
  to a gate-passed prop by the README alone. And one with no ComfyUI: a model from elsewhere finished and passed.
- **P9.4, the Comfy Cloud connection** sent one real job; the smaller memory presets run on a smaller card and their
  marks recorded. Where nobody has that card, the README says the presets are untried, as `docs\MAC.md` already
  says of a Mac.
- **P9.5, the forge uses Polysmith.** The forge's world queue is turned on with Polysmith as its finisher, and
  Phase 0's last item is closed: `lock_test.bat` with the forge's queue running and seen taking the card back.
  Decision 6 (a direct operation in the forge's connector in place of the hand-off door) is taken or left, in
  writing.
- **P9.6, decision 5** (paid add-ons bought to read) is closed as not needed if nothing here came to depend on one.

**Done when:** Phase 7's and Phase 0's "Done when" are both met and written.

---

## Order, and what can run side by side

1. The owner's push.
2. **P0**, one session, alone.
3. **P1, P3, P4** at once, three sessions; **P6** as a fourth if wanted. P4 does P4.1 to P4.3 on the heads it has
   and re-cuts (P4.4) when P1.6 names the head.
4. **P2** beside them or after P1, in its own files only. **P5** after P1.6. **P7** after P1.4.
5. **P8**, one session, when P1, P3, P4 and P5 have written their Done notes.
6. **P9**, with the owner.

Not in this build: the research tracks of section 13, which stay off the critical path.

## Rulings for the owner

Small, and none holds up P0:

1. **The three further skin subjects (P5.7):** which portraits (a dark skin, an older face, a bearded face).
2. **The principal tier's overdraw limit for hair (P4.5):** 16 as written, 22 as allowed once for one hair, or what
   the engine's frame time says.
3. **The second template (P2):** whether one more pass is wanted now, or after the first person passes.
4. **A clip for the film paths (P7.4),** or a drawn one.
5. **A computer that has never seen the forge (P9.3),** and whether anyone with a smaller card will run the presets.

## Done notes

Each block writes its note here, under its own heading, in the form the plan's notes use: what was built, what the
stills show now, what was not run or not built, rulings taken, faults found in others' files, what to try next.

### Done note, block P0 · the ground under the lanes (2026-12-13)

Built through Polysmith's own connector on the owner's computer: every change to the kit, the gate and the sets was
drawn by the engine and its stills read. **"Done when" is met**, with one thing said plainly: `look.parity` holds for
the packed person (the two stills are one picture), and its two stills still fail R0.2 on the hair's own black, which
is the hair lane's.

*Before any block.* The tree was already pushed (only this file and the plan were uncommitted). `tools\sweep.py`
found 13 lines in 7 files; it prints none now.

*What was built.*
- **P0.1.** `polysmith\ops_window.py` (the connector lists the window's operations: 158 operations in all, `asset.stage`,
  `settings.get`, `comfy.workflow_add` and the rest among them). `generate.model` sends a brought workflow when one is
  in use and records `workflow` in its stage. `licences.check` reads a brought workflow's own state. Three ledger
  entries (`pytorch`, `comfy_env`, `pixi`); comfy-env's LICENSE was read again at its source today (MIT). The test's
  sample path is neutral.
- **P0.2.** The kit's skin shader has its own light function (Burley diffuse, GGX highlight) and computes the light
  through thin skin itself: from the thin picture (millimetres of skin), the light's direction, and a sphere at the
  skull standing in the light's way. The engine's own transmittance is no longer written. `polysmith_person.gd` sets
  `units_per_metre`, `transmittance_depth` (4 mm in the file's units), the skull's middle and radius, and follows a
  moving head each frame.
- **P0.3.** `polysmith_hair_shadow.gdshader` and the person script's shadow twin (cut 0.9, as the Hair set), with the
  Hair set's light blur (2.0) given to the shared scene's shadowed lights and to a game's by `soften_for_hair(light)`.
- **P0.4.** The Head set on the shared scene (`docs\GATE.md` says what changed); its old scene moved to
  `gate\_moved\`. `look_head.py`'s clipped white is `picture.check` on the face's skin. `tests\test_look_head.py` has
  its script runner.
- **P0.5.** Five measures, each with its fixture and its test (`tests\test_buildp_ground.py`, 13 tests):
  `polysmith\look\face.py` (shape on the still with no light), `collar.py` (bulge and thickness), `texels.unpainted`
  (near white), `picture.card` with the patch facing the key, `teeth.py` (the row in the file; operation `look.teeth`).
  Wired where one line did it: the head's gate judges the flat still and the teeth, the body's gate the collar's shape.
  What each passes: the face measure passes the same head's still with no light; near white passes the kit's good
  head sheets; the key patch passes the shared preset's card. The collar and the teeth have no good figure of their
  own yet, so each passes a made one (a hollow line from neck to rim; the same mouth with its row seated lower).
- **P0.6.** `store.now()` is `log.local_now()`; so is the stamp of a moved-aside folder and of a Head set run.
- **P0.7.** `tools\review_sheet.py`: a banner on every sheet and a sheet for each asset, named from the run's folder.
- **P0.8.** Every asset's stage folders held against its record. Three no record names were written by the second
  worker (the curl subject's fourth hair asset: `27_hair_bones`, `28_hair_bones`, `29_hair_look`, 08:08 to 08:14);
  moved to `local\_moved\two_worker_window_20261213\` with a line each in `MOVED.md`. Every stage the record names
  from that window holds the model its record says (by hash).
- **P0.9.** The sweep: "stool" and "folding" are ordinary nouns a test thing's file name holds, as "chair" already
  was; the commit check's own fixture is in the sweep's list of what is there on purpose, with its reason.
- **P0.10.** Read first, both clean, neither used: KTX-Software (its Windows release is an installer only) and Basis
  Universal (source only). The encoder is the game engine's own, run as a program (`gate\gate_pictures.gd`,
  `polysmith\export_kits\pictures.py`, operation `pictures.compress`): nothing fetched, nothing installed. `skin.pack`
  and `person.deliver` write the folder beside the file; the kit loads from it; `skin.weigh` weighs from it.

*What the stills show.*
- **The ear lit from behind** (the tenth skin asset, stage `06_skin_pack`; runs `20261213-114431_skin` before,
  `20261213-162452_skin` after): before, thin red lines along the ear's folds; after, the whole ear filled with a soft
  red glow, a white rim where the light strikes it directly, no lines. The skin lane's own measure reads 0.76% before
  and 0.36% after (limit 0.5%). A faint smudge of glow stays on the cheek just in front of the ear: the thin
  picture's own ragged edge there (below, for the skin lane). The lit face, cheek, forehead and nose close-ups draw as
  before under the new light function.
- **The Head set** (the first subject, stage `199_head_join`, head file `198_head_lod`; run `20261213-161326_head`):
  lit by the kit's skin shader with a satin sheen, no clipped white, the card at 119. Against the kit's front still
  0.2 (was 27.4). `front_flat` shows the baked colour alone and shows the head's faults more plainly than the lit
  still: the violet smear from the brow's tail over the right temple, the dark nostrils, the smeared lips, the patch
  edges on the neck. With the jaw open the mouth is a dark hole with no teeth at all; on viseme oh two small white
  tips show at the top. Those are the head's, and now fail by name.
- **The packed person** (the body lane's third person, delivered as stage `16_person_deliver` from `12_body_lod`, with
  the tenth skin asset's `06_skin_pack` and the first subject's sixth hair asset's `64_hair_look`): 128.7 MB on the
  card from the real files (the person 122.0, the hair 6.7; budget 256). `look.parity`, hair held at rest: mean 0.0,
  95th 0.0. Seen: the hair hangs on the head (it had stood at the hip as a dark fin: the rig names its head bone with
  a prefix, and the kit looked for `Head` alone); no flecks under the strips, a soft shadow on the brow; the strips at
  the sides read as flat ribbons standing off the head and the temples are bare (the hair lane's known faults, and
  this hair was cut on a newer head than the one this body carries); the face is the older join's, with its smears.
- **The card under every preset** (`look.card`): skin facing the key reads (188, 160, 146) under `kit`,
  (224, 184, 157) under `neutral_studio`, (190, 159, 141) under `skin_soft`, and (255, 247, 225) under the studio
  light as first built, with the card at 190.
- **A thing under the corrected light** (a test chair): well exposed, highlights on the metal, nothing lost to dark.

*Numbers.* Pictures: 24 of a packed head compressed in 36 s: 112.7 MB on the card against 482.7 plain (20 BC7, 2 BC5,
2 BC4). Face: the first subject's outline against the portrait is 88% on the lit still (a fail) and 92% with no light
(a pass); nose to lip is +11% with no light (a fail the lit still passed at +7.5%). Collar, the body lane's third
person: rim passes, bulge 32 mm in the median sector (worst 95), 26 mm thick. Teeth: the fitted head's upper row sits
4.7 mm above the upper lip's edge with the jaw open; the same mouth with the row seated 7 mm lower passes every pose.

*Faults found and fixed inside the block.*
- **The older sets' light was the fault behind three lanes' clipped white.** The Thing, Body, Hands and Hair sets
  still read `gate\lights\neutral_studio.json`, which had exposure 1.0 (the card at 190, skin facing its key clipped).
  The hands' white backs (8 to 24%), the head clipped in four Body stills and the hair set's 2.5 to 2.8% were the
  preset's. Those two files now carry the kit's own values (a test holds them together); the old ones are in
  `gate\lights\_moved\`. **Every still those four sets draw is now about a stop and a half darker than before.**
- `person.deliver` took the newest stage with a model as its source, so delivering twice delivered a delivery and
  carried the skin's pictures twice (122 MB became 202). It takes the newest stage that is not a delivery.
- The kit hung no hair on a rig whose head bone has a prefix, and laid the hair by the skeleton's rest without the
  skeleton's own transform.
- The shared scene boxed a figure with hair by its meshes (0.85 m against 1.6) and framed the face three times too
  close: a skeleton with hips or a spine is always boxed by its bones.
- `finish_test` and `test_all` did not run `test_buildr_*` at all; `tests\test_buildr_hair.py` had no runner and no
  path to the repository. Four ledger entries of build R had no `patent_look` field, which failed `test_phase0`.
- `tests\test_buildf_kit.py` and `tests\test_buildr_skin.py` made true to the new shader.

*Not run or not built.* `finish_test.bat` and `test_all.bat` (the owner's). The quick tests ran in the Linux shell
beside the folder: every `test_buildp`, `test_look_*`, `test_finish_*`, `test_worker_*`, `test_buildf_*`,
`test_buildr_body`, `_hair`, `test_phase0`, `6`, `8` and `test_figures` passes there; `test_phase1` to `5` were not
run (they read models elsewhere), and the face finder does not load in that shell, so nothing that needs it ran
there (it ran in the head's gate). A brought workflow was never sent to a ComfyUI: none is in use on this computer,
so that path is checked by reading only. The Person, Body, Hands, Hair and Performance sets were not drawn. A lamp
(not a directional light) through thin skin keeps its shadow. The plain pictures inside a `.glb` are still decoded
at load before the compressed ones replace them: the card ends at the compressed weight, the load does not get
shorter. No KTX2 is written.

*Rulings taken.* The engine's own encoder, not a fetched one (above). An open mouth that shows no upper teeth fails:
on the first template as shipped the row sits 3 mm above the lip's edge with the jaw dropped, so the template itself
fails it. The patch facing the key fails a preset when a channel is at its top over half the patch, or 2% is clipped.
`look.parity` holds hair at rest in both projects (springs differ frame to frame). The Skin, Person and Performance
sets keep their own `_environment`; `look` is declared once, in `gate_head.gd`. The stages `14` and `15` of the body
lane's third person were this session's two false starts (a name missing in my own code, then the doubled delivery):
rolled back, their folders in the asset's `_moved\`.

*For the other lanes.*
- **P1, P7 (head, performance).** Seat the upper teeth by the lips' edge (`look.teeth`: no row on jaw open and viseme
  aa, two tips on viseme oh; 7 mm lower passes on the fixture). `front_flat`: nose to lip +11%.
- **P3 (body, hands).** The collar: bulge 32 mm, thickness 26 mm (`collar_shape` in `r0.json`). Draw the Body and
  Hands sets again before believing their clipped-white fails. Those two sets are still on their own scene:
  `docs\GATE.md` says what to change, and the Head set is now the worked example.
- **P4 (hair).** On the delivered person 13% of the front still is black (the hair's shadowed inside, under `kit`):
  R0.2 fails by name. The Hair set is on its own scene still, now under the corrected preset.
- **P5 (skin).** The thin picture has ragged spikes in front of each ear and specks on the lips and lids; the shader
  reads it wide to hide them, the picture should not have them. The ear passes its measure now: P5.1 has the look.
  `tests\test_buildr_skin.py`, `test_body_retone_lands_on_the_tone_and_keeps_light_texels`, fails in the shell: no
  skin is found on a hand one made tone darker than the very light head. The Skin set draws no `front_flat` (its own
  run), so a skin asset's shape is still judged on the lit still, and says so.
- **P8 (together).** The delivered person to start from is named above. `person.gate` was not run on it.
- **Left as found.** Three stage folders no record names that are older than the two-worker window: the curl
  subject's first hair asset's `20_hair_fallback` and `21_hair_look` (2026-12-11), and the first subject's head's
  `89_head_skin_detail` (no model: a stage that failed).

*What I would try next.* The Body, Hands and Hair sets onto the shared scene (three small moves, each with a parity
check), so that no set reads `gate\lights\` and those files can go to `_moved\`. A delivered `.glb` without its plain
pictures for games that load the compressed ones only.

### Note, after P0 · three faults P0's measures named, taken up at the owner's word (2026-12-13)

Not a block: the owner asked for the teeth (P1, P7), the nose to lip (P1) and the collar (P3) to be mended. Blocks P1,
P3 and P7 are otherwise as they stood, and none of their Done notes is written by this.

*The teeth (mended; `head.shapes`).* Read in the file with the mouth cut through its middle. Three causes, three mends:

- The rows could never show. On the first template as it ships the upper incisors' edge lies level with the upper
  lip's edge, and jawOpen draws that lip down 3 mm over it (4 mm on the fitted head, where a carried shape moves each
  point by its own neighbourhood's size and the lips come away from the teeth they frame; the lower lip stood 4 mm up
  over the lower row the same way). `shapes.rows_by_lips` now places the rows by the lips' line: in jawOpen each lip
  is put back off its row (at most 2.5 mm past where it rests against it), and what a row still lacks it comes
  toward the opening by as the jaw opens (at most 4 mm, in the shape itself). On the first subject: upper lip back
  6.6 mm, upper row down 3.8 mm, lower lip back 6.4 mm, lower row up 3.0 mm; the upper row shows across 79% of the
  open mouth (0% before), the lower 86% (7%). **Said plainly: the rows move a few millimetres with the jaw. Upper
  teeth do not do that in a skull; it is a rig's cheat, chosen because seating the row low at rest drew a white line
  in the shut mouth (tried first, seen in the still, taken back).**
- A white line in a shut mouth. The lips at rest leave a slit of 0.7 mm and slivers of the lower row stood in it (in
  every Head run before this one). At rest each row is drawn back 0.3 mm behind its own lip's edge, by the column
  that stands furthest (upper row up 0.8 mm, lower down 2.5 mm). `look.teeth` judges it now (the mouth at rest is one
  of its poses): P0's measure passed that still, so the number was wrong; the P0 fixture fails it by name.
- The shut-lip shape. `viseme_PP` gave mouthClose 0.6 over a jaw open 0.05. mouthClose is jawOpen's counterpart (it
  shuts the lips over a jaw open by the same weight): alone it drove the lips 10 mm through each other on the
  template as it ships, 15 mm on the fitted head. This was P1.4's "smeared, swollen" shut lip. It is 0.05 now, a
  test holds every viseme to it, and the correction made to jawOpen is taken from mouthClose so the two still meet.

Seen in the engine (run `20261213-172324_head`, stage `205_head_lod`): jaw open and viseme aa each show a row above
and a row below where there was a dark hole; viseme PP is two shut lips; the shut mouth's line is dark. The teeth's
three fails are gone from the run. Fixture and tests: `tests/test_buildp_head.py`.

*Nose to lip (part mended, still failing).* Two parts. (1) The camera: the Head set stood 7.5 eye distances from the
face, the portrait's camera 13 (the fit solves it); the nose's base, the lips and the eyes' corners lie at different
depths, so the nearer camera read the same face longer. The still with no light is now drawn from the portrait's own
distance (`front_flat_camera` in the run). Worth about 1.5 points. (2) The head itself: in the file the lips' line
lies 21.9 mm under the nose's base where the portrait's own (seen from its distance) asks for about 20.6. The still
reads +9 to +10% against a limit of 8 and crosses it from run to run. **Not fixed.** The cause is in the fit or the
bake at the lips (the painted lip line and the geometry's do not lie on each other, P1.4), and mending it re-fits the
head and moves the stage P4 and P5 build on: P1's to do, with its own stills. One thing found on the way for P1: the
template's "inner lip" points sit on the skin's own edge, 5 mm inside and above the lips' visible line, while the
portrait's inner-lip points are on the visible line; the fit pins one to the other at half weight.

*The collar (shape mended in the join; the person not rebuilt; the number still fails).* Read as profiles round the
neck. Two causes:

- The yoke ran steep by the neck and flat out to the cut, then turned down and in: a lid with a rim. In
  `join.shoulder_cap` its line is now a cubic from the neck's ring to the cut that leaves the cut along the body's
  own wall (the wall's lean is measured under the cut, by direction) and runs near straight between, as a trapezius
  does; the tucked apron is a hem of two rings laid 2 mm outside the body's own surface under the cut. In the engine
  (the first subject's head on its body, same run) the shoulders run from the neck to the arms as one slope; the
  disc with its rim over the chest is gone.
- `body.mend`'s `lay_collar` takes the yoke's lowest ring for its rim and brings it and the body's cut onto one
  line: on the third person it moved the rim 26 mm (108 at most) and the body's own cut 14 mm (93 at most). That is
  the thick rolled ring in the Body stills. **Not changed here**: with the new hem the rim already lies near the
  body, and the mend should then leave the geometry alone and only dress the collar; that wants its own stills.

`look.collar` on the new yoke, offline on the third person's body before any mend: bulge 19 mm in the median sector
(17 before), thickness 12 mm, R0.8's rim 5 mm off (10 before). The number does not move with the still. Part of that
is the measure's (it takes the hem's foot for the rim and reads a sector 45 degrees wide on shoulders that are far
from round); an attempt to mend the measure passed the shelf fixture and was taken back. **The third person
(`person_r3_3`) is as it was**: it needs its join made again from stage `03_hands_poses`, then the mend and every
stage after it. For P3.

*The head to look at:* `head_subject1`, stages `204_head_shapes` to `206_head_join`. Its shape at rest is the same as
`198_head_lod` but for the teeth (hidden parts); the lids were set again by `head.shapes` as on every run.

### Note, later the same day · the rest of those three, as one lane for all of P (2026-12-13)

The owner made this session every lane of P and asked for the rest. What was found changes two things said in the
note above; what stands now:

*Nose to lip: three causes found and mended, and it still reads +10%.*

- **The nod.** One picture cannot tell a short lower face from a head that nods. Left free, the fit solved the
  portrait nodding 9.9 degrees and made the head 7% long from the nose's base to the chin, seen square on, where the
  stills are judged. `fit_portrait` now holds each picture's camera level with the head (`LEVEL`) and its distance
  loosely to a portrait's (`FAR`: with the nod held, the distance ran to "no perspective"). Refit: 3.6 degrees, 11.6
  eye distances, the landmark error as it was (0.0244 against 0.0237). In the file, square on: nose to lip 0.228
  against the portrait's 0.232 (was 0.249), nose's base to chin 0.698 against 0.678 (was 0.727).
- **The lips' paint.** The bake pinned the portrait to the head by its landmarks but not the lips' inner line, and the
  template's inner-lip points lie inside the mouth. The portrait's lip line was painted 2 to 3 mm down the lower lip:
  a second mouth line. It is pinned now onto the line seen between the head's shut lips (`landmarks.lips_seen_line`).
  In the close-up the paint's line lies on the slit.
- **The camera's distance** (the note above).
- **Still failing: +10% on the still, where the file says -1.4%.** A face finder reads the still; the file's number is
  between the head's own points. What is left between them is the nose: its base is the melted nostrils of P1.3, and
  the finder's point there is not the head's. Not mended. Drawing the unlit still in the portrait's solved turn was
  tried and taken back (it read worse: the turn was the fit's error, not the portrait's).

*The collar: the shelf is gone in the measure and in the stills; the back is open and the collar's dress is wrong.*

- `look.collar` read a straight yoke as bulged by 19 mm. Three faults in the measure, each mended, the shelf fixture
  still failing by name and the third person as it was delivered (stage 12, moved) still failing (13 and 22 mm,
  26 mm thick): the neck's middle was taken from all the collar's points, not its top; one line was drawn from the
  widest points of 45 degrees (now five slices, their middle one); the hem on the body's wall was read as the rim
  (what lies within 8 mm of the body is hem). Thickness counts only a surface that faces the way the collar does (a
  neck standing inside a yoke is not what the yoke is laid on).
- The hem's points are laid on the body in their own direction; `lay_collar` takes the collar's long lower edge for
  its rim (a three-point nick was taken for it and moved 76 mm), and does not meet a rim to a cut that is far from it
  (over 20 mm in the median or 60 at most): its near points go to the body's surface and the rest stay.
- The third person made again from `03_hands_poses` (join, mend, skin, hands' paint, weights, roughness, correctives,
  motions, levels, delivery: stages 35 to 44; the three earlier tries are in its `_moved\`). Body set
  `20261213-185134_body`: the collar's bulge 5.0 mm in the median sector (32 before), and in the stills the shoulders
  run from the neck as a slope, no ring. **Three things are wrong with it, none mended:**
  1. **Behind, the collar hangs over nothing.** The body's only surface there was its own hair, the hem lay on it, and
     the same mend takes that hair off: the rim is 85 mm off at the 90th percentile, 2.46 m of open edge can be seen,
     and the bulge is 17.6 mm in that sector. The old route closed this by dragging the cut to the rim, which made the
     ring. It wants the rim met to the cut only where the body is gone, and nothing dragged elsewhere.
  2. **The collar's dress.** Each collar face takes the colour of the body face its column lands on; the rim now
     reaches the chest's pale panel, so the collar is streaked pale and violet in saw teeth across the upper chest.
  3. The body lane's own shoulders number went from 0.76 to 0.82 (limit 0.75: "a funnel").
  The body's other fails (the faceted chest, the hair left over, black stills) are as they were.

*The head to build on* is `head_subject1` `221_head_lod` (fit `208_head_fit`, bake `216_head_bake`). Its lower face
moved: P4's hair and P5's skin were cut and made on the head before it (`198_head_lod`) and want making again on this
one. Stage `207_head_fit` is the same fit without the distance held: a live stage, superseded by 208.

*Handed on (2026-12-13, evening).* One change after the note above is in the code and **not yet drawn**:
`mend.lay_collar`, when the body's cut is far from the collar's rim, now moves neither and still stitches the strip
between them (`stitched_without_moving`), to close the open back. `tests\test_buildr_body.py` passes; the third
person has not been made again with it. First thing for the next session: `asset.rollback` `person_r3_3` to
`03_hands_poses`, `recipe.person_principal` (skip body.proportions, hands.graft, hands.poses, body.surface,
hands.gate; head `head_subject1`; skin.body tone_from `head_subject1_skin_4`), read `r0.json` (collar, collar_shape,
torn) and the shoulders' stills from behind, then `person.deliver` (skin `head_subject1_skin_10`, hair
`hair_head_subject1_6`). Scratch and the offline yoke harness are in `local\tmp\p3\`.


### Note, at night the same day · the collar's back, the nose, and the head built on again (2026-12-13)

Every lane of P at the owner's word, in the order he gave. Each change was drawn by the engine and its stills read.
**The head to build on is now `head_subject1` `243_head_lod`** (fit `223_head_fit`, bake `230_head_bake`, joined for
the Head set as `244_head_join`). On it: skin `head_subject1_skin_11` (`06_skin_pack`), hair `hair_head_subject1_7`
(`09_hair_look`, made from fit `223`), and the third person delivered as `person_r3_3` `110_person_deliver` (joined to
`243_head_lod`, its body toned from `head_subject1_skin_11`): 128.7 MB on the card.

*Fixed (drawn and read).*
- **The collar's open back.** The handed-on change ran first (stitched without moving, run `20261213-192336_body`):
  the back closed (torn edges 0.015 m) but the strip hung as a curtain over a hollow, because the body's hair, the only
  surface there, was relaxed with a free top edge and drew in toward the neck. The hair's open top edge is now set on
  the collar's rim, its points laid on a smooth surface through the body round it, its faces turned outward. From
  behind (`shoulders_close_back`, a new still in the Body set) the back is one dark surface under the yoke.
- **The collar's dress.** The streaks had three causes, each seen in the stills: the collar took whatever its column
  landed on (the pale panel, the violet emblem); a band of the body above the rim stood through the collar (the violet
  column); and the collar's material kept the clothing's relief map, read at one point per face (a chequer of light and
  dark teeth). Now it wears the clothing round it (L* 7.7, 92% of the band), the band is pressed under the hem, the
  collar's copy has no relief map and its normals are made again. Front and three-quarter: smooth black leather.
- **The funnel (0.82).** The yoke's measure could not see a joined body Blender had renamed `Body.001`, so
  `body.yoke` never ran on the joined figure. It sees it now and runs after the mend: 0.80 to 0.61, passes.
- **The nose (P1.3).** The nostrils' open rings and the dark spot by one wing were the fit, not the bake: the identity
  fitted to the portrait had melted the nose's base, and the fit carried that form. It carries the template's own base
  now (sized by the skin round it). The rings are gone in clay and in the engine, the spot is gone from the bake, and
  **nose to lip passes** on the unlit still (it read +10%). Cost: the fit's landmark error 0.047 to 0.058.
- **Black stills.** The Body set's 7 to 33% black were a figure in black leather, well lit: the number was wrong. Each
  Body and Hands still is drawn again unlit; black is judged where the surface itself is not black (fixture
  `body_dark_clothes_*`; a skin drawn black still fails). All pass.
- **The body's own hair left over** passes (the laid hair now takes the clothing's colour where it lies).
- Also found and fixed: `polysmith_look`'s normals and weights shadings failed on Blender 5 (`ATTRIBUTE` is `VERTEX`
  again); a hair mark carried from an earlier hair asset was taken as lifted on this one's split because the folder
  names matched (`hair.field` stopped on an index); `hands.paint` took the newest skin asset of the head, not the tone
  `skin.body` gave the body; a picture coordinate of exactly 1 wrapped to 0 and drew ten hand faces across the whole
  sheet; the hands' toning shifted a* and b* flat and turned pale texels blue-white (the palms in the stills).

*Not fixed.*
- **The collar's shape.** `look.collar` reads a bulge of 13 mm (median; limit 6): the yoke ends in a visible rolled
  edge over the panel in front and a jagged hem ledge behind. Rim and torn edges pass.
- **The faceted chest (48%).** Not touched: `body.surface` stayed skipped as the hand-over asked.
- **The hands.** Better, not passing: 13.0% and 8.8% near white under their faces (were 28 and 20 on this head's tone),
  palms 3 to 6% near white (were 6 to 11), the two hands 3.1 apart (pass). White flecks stay on the knuckles: they are
  in the hand's picture before `hands.paint` and its fill does not find them.
- **The head** (`20261213-210041_head`): the left eye's white 33%, a hard step on the three-quarter left (36 mm) and
  the smile (32 mm), the forehead 15.1 from the portrait's, head height 0.151 and eye line 0.918 on the body. A violet
  smear over one temple is the portrait's eye make-up carried past the brow, not its hair. Teeth tips show in the shut
  mouth's 0.3 mm slit.
- **Skin `head_subject1_skin_11`** (`20261213-215203_skin`): bands on one cheek (0.98 per 100, limit 0.5), the ear's
  lines 0.54% (limit 0.5), face to hand 9.2, four hard edges on the sheet (25 to 44 mm). Its face reads far cleaner
  than the head set's own bake: no temple smear.
- **Hair `hair_head_subject1_7`**: fails likeness (outline 0.47 against the portrait, 0.24 bare), a crown step 51 mm,
  a crumpled shell; the library route did worse and was not kept. It is bob length; the portrait's hair is long.
- The delivered person's performance is `head_subject1` `103_perform_sing`, made on an older head: not made again.
  `head_subject1_skin_11` was joined for its own neck stills to `222_head_join` (the newest join when it was made).

*Tried and taken back.* Dropping the body's band under the collar (the cut was no longer one loop: torn 1.3 m), then
zipping the cut to the rim edge by edge (torn 1.9 m). Re-triangulating the laid hair as one sheet (it opened 1.35 m of
edge at the clothing). Turning each eye to sit its iris in the middle of its opening (gazes 12 degrees apart, the white
the same). The teeth held 1.2 mm behind the lips at rest (the tips stayed; a half-open mouth then showed the upper row
on 43% of its width). Baking only skin-coloured portrait pixels inside the oval (it dropped the cheek in shadow).

*Tests.* `tests\test_buildp_pass.py` (10, all pass); `test_buildp_head`, `test_buildp_ground`, `test_buildr_body`,
`test_buildr_hair` pass in the Linux shell. `finish_test.bat` and `test_all.bat` are the owner's.

*What I would try next.* The hands' flecks at their source (the graft's picture, before `skin.body`). The collar's
rolled edge: end the yoke's line on the body's own slope instead of turning it down into a hem. `body.surface` on the
chest with its stills read. The left eye's opening fitted to the portrait after the ball is seated (P1.2 as written).

---

**2026-12-13, late at night: "fix the rest" (Claude).** Built on `person_r3_3` from `94_body_join_head` (the join
itself not made again); delivered as `134_person_deliver` from `133_body_surface`, with `head_subject1_skin_11`'s
pack and `hair_head_subject1_7`'s `09_hair_look`: 128.7 MB on the card.

*Fixed.*
- **The hands.** Hands set `20261213-225231_hands` passes: no unpainted texels on either hand's picture, no palm over
  the limit. Two causes. `skin.body` shifted melanin and blood by the median's difference, which drove light texels
  past white: now it scales them by the ratio. And the palm measure counted the key light's sheen on pale skin as
  unpainted: it now judges near white only where the unlit copy is near white too (fixture `hands_lit/`).
- **The faceted chest, by the number only.** `body.surface` now refines the close-up level up to 60,000 faces:
  shape facets 48% to 43% (limit 35%), shading 0.2%. The chest stills look as they did, slightly rounder. Still failing.
- **The collar's bulge.** `body.mend` draws the collar in to the straight neck-to-rim line: bulge 4 mm median, 6 worst
  (was 13 and 17). The rolled edge in front is gone.

*Not fixed.*
- **Body set `20261213-225307_body`** fails on three things:
  - facets 43%;
  - `forearm_twist_close` clipped white 2.6% (limit 2%);
  - **the collar is thick**, 29 mm over the surface under it. This was not judged before, because too little of the
    collar had anything under it; now it is. In the stills it is the collar's lower edge standing over the chest as a
    ledge, front and back, as before.
- **The chest's lumps.** The brooch drawn as a cone on the pale panel, and the dark shard at the breastbone, are in
  the subject's own mesh. Refining does not change them, and smoothing them did not either.
- **The head, skin `_11`, hair `_7` and the performance.** Not touched tonight. Their fails stand as in the note above.
- `tests\test_buildr_skin.py` fails `test_body_retone_lands_on_the_tone_and_keeps_light_texels` on the lightest tone:
  `skin_pixels` finds no skin in the made patch. It fails the same with the code as committed, so it is older than
  tonight; I did not chase it.

*Tried and taken back.*
- Splitting only the sharp edges along their length. It cannot round a tube, and with a rotation bug it opened 78 m
  of edge. The bug is fixed and tested (a closed ball stays closed).
- Making the shading normals again from the refined surface. The body's own unevenness showed as a crumpled sheen
  while the number passed.
- `soften_spikes` on by default. The facets reached 28%, but the body under the pale panel came out through its lower
  edge as a row of dark teeth, and the brooch looked the same. It is now `soften: true`, off.
- A Taubin smoothing of the whole body, from the earlier note, is no longer the route.

*Tests.* `tests\test_buildp_pass.py` (16, all pass). It adds:
- the refine on a ball (closed, rounder, old points and a held point kept);
- a tube by faces against by edges;
- a seam split at one place;
- a spike smoothed with a crease and the rest kept;
- the retone keeping light texels;
- a lit palm against a painted grey-white patch;
- the collar drawn to its line.

`test_buildp_head`, `test_buildp_ground`, `test_buildr_body`, `test_buildr_hair` and `test_look_head` also pass in the
Linux shell. `tools/sweep.py` is clean.

*What I would try next.*
- The collar's hem: end the rim where the body under it meets the straight line, instead of over the chest.
- The brooch and the shard: mark them (like the worn pieces) and lay them onto the panel's surface.
- The head's lane (P1.2 on), then skin and hair made again on `243_head_lod`, and a new `perform.sing`.

What is left on the first subject is cut into its own build: `docs\BUILD_CLOSE.md` (build Q).
