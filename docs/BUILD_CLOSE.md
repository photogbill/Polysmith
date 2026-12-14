# Build Q · The first subject closes

Cut on 2026-12-13, late, from the foot of `docs\BUILD_PASS.md` (its Done notes up to "late at night: fix the rest").
Build P set out to get one principal person through every set. Its sessions brought the hands through, the collar's
bulge under its limit, the head's nose to the lip, and put a delivered person on the card. The fails below are what
is left on **the first subject**. This build is those fails and nothing else, in the order that ends with the first
subject passing every set in the engine. The other subjects, the second template, build S and the release stay in
`docs\BUILD_PASS.md` as they are written there.

## Where the first subject stands

Each line is a fail as the newest run measured it. The run is named so a session can read its stills before
changing anything.

| Lane | Asset and stage | Newest run | Still failing |
|---|---|---|---|
| Head | `head_subject1`, built on `243_head_lod` (fit 223, bake 230, shapes 242; joined as 244) | `20261213-210041_head` | left eye's white 33% of its opening (32% eyes close); hard colour steps on the three-quarter left (two, the longest 36 mm) and the smile (32 mm); forehead 15.1 from the portrait's; head height 0.151 of stature, eye line 0.918, neck at the collar 1.046; teeth tips show in the shut mouth's 0.3 mm slit; a violet smear over one temple (the portrait's eye make-up carried past the brow) |
| Hands | `person_r3_3` | `20261213-225231_hands` | passes |
| Body | `person_r3_3`, `133_body_surface` | `20261213-225307_body` | the shape's facets 43% (limit 35%); `forearm_twist_close` clipped white 2.6% (limit 2%); the collar stands 29 mm over the surface under it (limit 8): its lower edge is a ledge over the chest, front and back |
| Body, seen not measured | same | same | the brooch on the pale chest panel is drawn as a cone of large faces; a dark shard stands at the breastbone with a fan of thin faces round its tip. Both are in the subject's own mesh |
| Skin | `head_subject1_skin_11`, `06_skin_pack`, made from an older head | `20261213-215203_skin` | bands on `cheek_280` 0.98 a 100 px (limit 0.5); the ear's lines 0.54% (limit 0.5); face to hand 9.2 (limit 6, measured before `skin.body`'s ratio retone); four hard edges on the sheet, 25 to 44 mm |
| Hair | `hair_head_subject1_7`, `09_hair_look`, made from an older head | `20261213-214709_hair` | likeness: outline 0.47 against the portrait, bare 0.24; a 51 mm step on the crown; a crumpled shell; the head under the hair measured as having no skin on it. It is bob length, but the portrait's hair is long |
| Performance | `head_subject1` `103_perform_sing`, made on an old head | never passed the Perform set | made again on the head to build on, then drawn in the engine |
| The whole person | `person_r3_3` `134_person_deliver` | the Person set not drawn since build R | everything above, then the Person set |

One test fails on the code as committed, older than build P's last night: `tests\test_buildr_skin.py`
`test_body_retone_lands_on_the_tone_and_keeps_light_texels`. On the lightest tone pair, `skin_pixels` finds no skin
in the made patch, so `retone_pixels` returns nothing.

## Rules for this build

Build P's rules stand as written, all of them. In particular:
- a public repository: no person, no game and no computer's paths in code, comments, docs, logs or test data;
- no commit and no push;
- nothing deleted: what is replaced is moved (`asset.rollback` does it);
- quick tests only, since the owner runs `finish_test.bat` and `test_all.bat`;
- find the newest runs yourself;
- name the stage you build on;
- no source file saved while a job you queued waits or runs.

Added, each from what build P's last session met:

- **A still beats a number in both directions.** A number that passes a plainly wrong still is a bug in the number,
  as before. A number that fails a still that is plainly right is also a bug in the number, but it is only called one
  with a fixture that shows both: the still cropped into `tests\fixtures\look\`, with its unlit copy from
  `own_colour\` when the set draws one. The palm's near white was such a case.
- **Nothing moves a surface that has another lying over it.** A worn panel, a collar or a strap lies over the body.
  Smoothing or refining must hold the surface underneath, or check it is still under after the move. Build P's lump
  smoothing pushed the body out through the chest panel's lower edge as a row of dark teeth.
- **Read the close stills before and after every surface change.** Read the chest, shoulders and collar close stills
  (`chest_close_three_quarter`, `shoulders_close_three_quarter`, `shoulders_close_back`). Write down what changed. A
  surface change whose stills got worse is taken back, even when its number passed. This happened twice in build P.
- **Three tries, then a ruling** (build P's rule), counted across builds. Build P has already tried these:

  | Fault | Tries so far |
  |---|---|
  | The chest's facets | Taubin over the whole body; refining by edges and by faces; lump smoothing |
  | The left eye's white | centring the iris in its opening |
  | The shut-mouth teeth | moving the teeth back to 1.2 mm |
  | The collar | dropping the band under it; zipping the cut; drawing it in to its line (kept) |

  The next attempt at each begins by writing what is different this time.
- **No stop for a ruling or a look.** This build runs unattended. Where it reaches a ruling, it takes the default
  written under "Rulings for the owner", says in its Done note that it did, and carries on. Where a "Done when" asks
  for the owner's look, the look comes in the morning: the session writes what it read and goes on. A fault that
  is still failing after its try in this build gets its verdict written down, and the session moves to the next item.
  It does not stay on it.
- **The session ends only when every block is done or nothing more can be done.** When a block's Done note is
  written, the next block starts. If the worker, the engine or the computer stops answering, retry once after a
  few minutes. If it still does not answer, write where things stand at the foot of this file and stop there.

**Read first, every block:** this file; the Done notes at the foot of `docs\BUILD_PASS.md`, the last three above all;
`docs\GATE.md`; the lane's own page in `docs\`; the newest run of the lane, named above.

## Block Q0 · The ground

Small, and first, so that every later block runs on tests that pass.

- **Q0.1, the old failing test.** Find why `skin_pixels` takes no texel of a made patch on the lightest tone pair.
  The melanin floor (0.35 of the head's), the blood-to-melanin ratio band, or the shade ceiling: one of the three
  shuts a pale skin out. Fix it there, so a pale hand is retoned like any other. Then run
  `tests\test_buildr_skin.py` and `tests\test_buildp_pass.py`. Do not loosen the test.
- **Q0.2, the asset's stage chain written down.** `person_r3_3` has been rolled back and built again many times.
  Write, in Q0's Done note, the stages the person is built from now:
  - the join: `94_body_join_head`, and which head stage it carries;
  - the mend: `124_body_mend`;
  - the surface: `133_body_surface`;
  - the delivery: `134_person_deliver`.

  Q3 and Q6 build from that list.

**Done when:** the two test files pass in the shell and the chain is written.

## Block Q1 · The head is the portrait

Folders, and what to read, as build P's block P1 writes them. Build on `243_head_lod` until this block names a new
stage. Every change is followed by a Head run and by reading front, both three-quarters, profile, eyes close and
smile beside the portrait.

- **Q1.1, the left eye's white (P1.2 as written, not yet tried).** Seat the ball first. Then fit the lids to the
  portrait's eye contour: upper and lower lid points from the portrait's landmarks, carried through the fit's camera.
  Size the iris to fill the portrait's share of the opening. Aim each ball from the still (R0.5), not from the
  socket's middle: centring the iris in its opening was tried, and the gazes came out 12 degrees apart. Judge on both
  `eyes_close` and the front still: the white must be under the limit in both, and the two eyes alike.
- **Q1.2, the hard colour steps.** Two steps remain on the three-quarter left (36 mm the longest) and one at the
  smile (32 mm). Build P cut hair-like portrait pixels out of the bake (`hair_like`, `feature_mask`).
  - First find where each step lies on the sheet: the `parts\` stills, and R0.6 on the sheet with its places.
  - A step at the portrait's weight edge on the face's side is fixed in the bake's feathering, or by taking the
    side's colour from `head.views`' own three-quarter picture (P1.1 as written).
  - A step at the smile that only shows on the smile shape is the bake meeting a fold the portrait never saw open.
    Fill the fold's texels from the skin beside them on the sheet, the same way the lids' edges are coloured.
- **Q1.3, the forehead's colour.** It is 15.1 from the portrait's in the eyes' close-up. Measure the forehead patch
  on the sheet against the portrait's forehead (CIELAB, median). If the base skin shows through where the portrait's
  weight is low, raise the portrait's weight over the forehead up to the hairline the feature mask now finds.
- **Q1.4, the violet smear over the temple.** The portrait's eye make-up runs past the brow. Bound the make-up layer
  the bake takes from the portrait by the eye ring dilated to the brow's outer end, no further. This is P5.4's brow
  pass from the head's side.
- **Q1.5, the teeth in the slit.** Moving the teeth back was tried at 1.2 mm. The tips went, but a half-open mouth then
  showed the upper row on 43% of its width, which broke `test_the_rows_are_placed...`. Try this instead: close the
  0.3 mm slit itself at rest, with the shut-lip shape's lip line from the fitted head's own lips (P1.4 as written),
  so nothing behind the lips can be seen at rest and the teeth stay where speech needs them.
- **Q1.6, the head on its body.** Head height is 0.151 of stature (profile 0.145), the eye line 0.918, and the neck
  at the collar 1.046. Settle the head's scale and the eye line's height over the collar in the head's stage as
  numbers, as P1.5 writes it. Then make the join again on the person (Q3.4) to read them in the engine.
- **Q1.7, the head to build on.** When the head's shape and bake have stopped moving, write the stage's name in the
  Done note as **the head to build on**. Q2, Q4 and Q5 build from it and no other.

**Done when:** the first subject's Head run passes R0.2 to R0.6 with the eye, steps, forehead and proportions above.
The session must also have read the seven stills beside the portrait and written what it saw. The owner's look
comes later and does not hold up the next block.

## Block Q2 · Skin on the head to build on

After Q1.7. Folders as P5's.

- **Q2.1, a new skin asset** from the head to build on, named by its stage (`recipe.skin`), not from skin `_11`.
  Write the head stage in the skin asset's own record.
- **Q2.2, measure before mending.** Draw the Skin set on that skin and on the person Q3 leaves. Two things that were
  failing may now pass:
  - face to hand (9.2) was measured before `skin.body` retoned by ratio;
  - the cheek's bands may have been the old head's bake.

  Write the new numbers first. Fix only what still fails.
- **Q2.3, the cheek's bands.** If `cheek_280` still bands over 0.5, find whether the bands are in the sheet (the
  pores tile's period, the wrinkle sets' steps) or in the shading (the thin picture's steps under the swept light).
  Each has its own fix: a smoother tile, or a blurred thin picture. Read the swept-light stills at 40, 160 and 280.
- **Q2.4, the ear's lines.** The ear's lines read 0.54% against a limit of 0.5, close. Ease the ear's thin picture
  where its gradient is steepest, and check the backlit still still reads as a glow.
- **Q2.5, the sheet's hard edges.** Four edges remain, 25 to 44 mm: the base's lid and mouth-corner patches (P5.3).
  Close them in the base, not over it.

**Done when:** the Skin set passes on the first subject with head, neck and hands as one skin, bare and made-up,
the stills read beside the portrait.

## Block Q3 · The body

It can run beside Q1, except Q3.4. Folders as P3's: `polysmith\body\`, `polysmith\ops_body*.py`, `gate\body_sets\`,
`docs\BODY.md`. Build from the chain Q0.2 wrote.

- **Q3.1, the brooch and the shard, as marked pieces.** Spike detection could not separate them from the clothing's
  folds: build P's `soften_spikes` found about 1,700 "spikes" over the body. Find them the way `body.mend` finds worn
  pieces instead: by mark, or by colour and shape.
  - The brooch is the pink round on the pale panel. Its faces are the pale panel's material within the pink's
    outline.
  - The shard is a small separate ridge at the breastbone. Find it as a short line of sharp edges (under 0.15 m)
    with a fan of thin faces round its top.

  Lay each piece onto a smooth surface fitted to the ring of the panel or body round it, the quadric fit in
  `polysmith\body\refine.py` `_flatten_lumps`. Move only that piece, never what lies under it. Make its normals
  again. The brooch keeps its picture, now printed on a flat panel. Read the chest stills before and after.
- **Q3.2, the collar's hem ledge.** The collar's rim lies on the body behind and at the sides, but in front its
  straight line from the neck ends over the chest panel, so the collar's lower edge stands as a step: 29 mm thick by
  `look.collar`. End the collar where its line meets the body's surface: find, at each angle, the height where the
  body's surface comes within 3 mm of the collar's straight line, and lay the rim there. Then stitch it as
  `lay_collar` already does. If the body under the collar dips away (the panel's top edge), the rim follows the
  panel. Read `shoulders_close_three_quarter`, `shoulders_close_front` and `shoulders_close_back`.
- **Q3.3, the faceted shape: this is the fourth try.** Write first why the three tries did not end it:
  - Taubin moved a worn piece 83 mm;
  - refining cannot go past the tier's budget, and the subject's own mesh is 34,000 faces;
  - lump smoothing pushed the body through the panel.

  Then, after Q3.1, measure again: the brooch's cone and the shard are part of the 43%. If it still fails:
  - Look at where the faceted faces are seen. The shading facets are 0.2%, so the shape's facets can only show at
    the outline. Draw a still of the facet mask and compare it with the stills' outlines.
  - If the 43% sits mostly where no still can see a facet, the measure counts what cannot be seen. Make it judge the
    faces that lie on the outline of some set's still. Add a fixture: the chest close still with its facet mask.
  - If it sits on the outline, the honest answer is more faces. Ask the owner to rule (below) on letting a principal
    subject's own coarse mesh refine past the tier's budget.

  Do not take a fifth try: take the ruling's default (below) and move on.
- **Q3.4, the head joined again.** When Q1.7 names the head to build on, make the join again on `person_r3_3`, from
  its hands stage (`03_hands_poses`), with that head stage named. Then run the chain:
  - `body.mend`, `body.yoke`;
  - `skin.body`, toned from Q2's skin asset;
  - `hands.paint`, weights, roughness, correctives, motions, lod;
  - `body.surface`;
  - the Hands and Body sets.

  Read the head-on-body stills for Q1.6's numbers.
- **Q3.5, the forearm's clipped white (2.6%).** The clipped part is the cream chest panel and the leather's sheen
  under the key light, both inside the forearm still's frame. Compare the clipped pixels with the still's unlit copy:
  - Where the panel's own colour is already near white, it is clipped by the light and the material's sheen. Set the
    cloth's roughness by region in `body.roughness` (the panel is cloth, not leather).
  - Where its own colour is not near white, the sheen is too strong. Fix it in the material, not in the measure.

**Done when:** the Body and Hands sets pass on the first subject with the head to build on joined. The chest,
shoulders (front, three-quarter and back) and forearm stills must also have been read, and nothing worse than in
`20261213-224645_body` written down.

## Block Q4 · Hair on the head to build on

After Q1.7. Folders as P4's.

- **Q4.1, a new hair asset** cut from the head to build on, named by stage. The marks are carried from `_7` (build P
  fixed the carry so it reads the right split).
- **Q4.2, the length.** The portrait's hair is long and the split made a bob, so the outline against the portrait
  (0.47) cannot pass while the length is wrong. Find where the length is lost:
  - the split: the generated model's hair below the shoulders taken for clothing (P4's colour and grain rule for
    hair against dark clothes);
  - or the groom: strands stopped at the collar.

  Read the generated model's back and side views beside the portrait before changing a rule.
- **Q4.3, the crown.** Fix the 51 mm step and the crumpled shell as P4.2 writes them: a continuous base layer laid
  flat along the flow over the crown, the shell smoothed or replaced only in its crumpled patches.
- **Q4.4, skin under the hair.** The Hair set read the head under the hair as having no skin. Judge the hair on the
  head with Q2's skin on it (P4.4), not on a flat tone.

**Done when:** the Hair set passes on the first subject with R0.7's numbers, on a head with skin. The session must
also have read front, profile, back, crown and hairline beside the portrait.

## Block Q5 · The line, on the head to build on

After Q1.7. Folders as build P's P7.

- **Q5.1, `perform.sing` again** on the head to build on, with the same line and sound as `103_perform_sing`.
- **Q5.2, the Perform set in the engine,** with its stills and film. The mouth judged as R0's "open jaw leaves the
  middle of the face" measure judges it. Read the open-vowel and closed-consonant frames beside the portrait.

**Done when:** the Perform set passes once on the first subject, and its film has been watched frame by frame at the
consonants.

## Block Q6 · Together

After Q2 to Q5.

- **Q6.1, deliver** `person_r3_3` from the stage Q3.4 leaves, naming Q2's skin asset and Q4's hair asset in the call.
  The performance must be Q5's (name it). Within the tier's 256 MB on the card.
- **Q6.2, the Person set** through the engine kit: full length, the face close beside the portrait, the head turning
  with its hair, a walk, the sung line, the budget.
- **Q6.3, what the owner runs.** `finish_test.bat` and `test_all.bat` are the owner's. The Done note says which
  contact sheet in `local\run\` to open first.

**Done when:** the first subject passes Head, Hands, Body, Skin, Hair, Perform and Person in the engine. The owner
looks in the morning.

## Order, and what can run side by side

Q0 first. Then Q1 and Q3.1 to Q3.3 and Q3.5 side by side (the body's surface does not depend on the head). When Q1.7
names the head to build on, Q2, Q4, Q5 and Q3.4 can start. They share the worker, which runs one job at a time, so
queue in turn and never save a source file while your own job waits. Q6 last.

## Rulings for the owner, and the defaults a session takes without them

The session does not wait for these. It takes the default, says so in its Done note, and the owner can overturn it.

- **The faceted shape, if Q3.3 reaches it.** One of three. **Default: (b) if the facet mask shows the faces are
  mostly where no still sees an outline, with its fixture; otherwise (c), the number left failing and written
  down.** (a) waits for the owner, because it changes the tier's budget.
  - (a) let a principal subject whose own mesh is coarse refine past the tier's 60,000 faces (the session measures
    first, offline, what 75,000, 90,000 and 120,000 give);
  - (b) judge the shape's facets only where some set's still can see an outline;
  - (c) accept the subject's own mesh as it is, with the stills read.
- **The brooch.** Laid flat, it loses its relief and becomes a printed emblem. If it should keep a raised shape, it
  needs a modelled piece (the object lane's), not a mend. **Default: laid flat.**
- **The hair's length.** The target is the portrait's long hair unless the owner says the bob is wanted. **Default:
  long, as the portrait.**

## Done notes

Each block's Done note goes under its own heading here, with its additions to `COMMIT_MESSAGE.txt` (only what
Polysmith can now do), and its lane's page in `docs\` made true. Then the next block in the order starts. After Q6, or
when nothing more can be done, the session writes one closing note: what passes, what does not, which defaults it
took, and what the owner should look at first.

### Done note, block Q0 · the ground (2026-12-13, at night)

*Q0.1, the old failing test.* It was the ratio band. A pale skin's blood term is near zero (0.03 over a melanin of
0.8), so the ratio of blood to melanin between two pale skins was a factor of six and `skin_pixels` took no texel of
a pale hand; two ratios that were both under 0.001 were clamped and always agreed, by accident. `skin_pixels` now
compares by factor only where a texel's ratio is over a floor (0.02) and outright (within 0.06) under it. On the first
subject the mask is the same texel for texel (163,760 and 300,510 on the body's and the hands' pictures of
`125_body_yoke`), so nothing made tonight changes. A first version that added the outright band everywhere took 36%
more of the clothing's picture on the first subject and was narrowed before anything was made with it.
`tests\test_buildr_skin.py` (8 run, the engine's one skipped in the shell) and `tests\test_buildp_pass.py` (16) pass.
The test was not loosened.

*Q0.2, the chain `person_r3_3` is built from now.*
- hands: `03_hands_poses` (from `02_hands_graft`, `01_body_proportions`, `00_in`);
- the join: `94_body_join_head`, from `03_hands_poses`, carrying `head_subject1` `243_head_lod`;
- the mend: `124_body_mend` (steps worn, hair, collar, holes), then `125_body_yoke`;
- `126_skin_body` (toned from `head_subject1_skin_11`), `127_hands_paint`, `128_body_weights`, `129_body_roughness`,
  `130_body_correctives`, `131_body_motions`, `132_body_lod`;
- the surface: `133_body_surface`;
- the delivery: `134_person_deliver` (skin `head_subject1_skin_11`, hair `hair_head_subject1_7`).
