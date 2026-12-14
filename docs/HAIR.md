# The hair lab (section 6 of the plan)

Hair is made from a **head asset** that has been through `head.fit`: its likeness target (the generated head-and-shoulders
model) and the template head wrapped onto it, which is also the scalp. `hair.new` makes a hair asset from it (the head
asset is only read). Everything is made in the target's own frame and units, the same frame the head's stages write
their head in, so the hair's file lies on the head's file as it is; `head.join`'s placement (`head_scale`,
`translation_m`) puts both on the body. Real sizes come from the eyes: the fitted eyeballs' centres are taken as 63 mm
apart.

## The stages

| Stage | Operation | What it does | What it says |
|---|---|---|---|
| — | `hair.new` | a hair asset from a head asset: the target as stage 00, head.fit's result copied into `in\head_fit.npz` | the head and fit it came from |
| R1 | `hair.split` | each face of the target is hair when its colour is not skin and it lies outside the template's skin by 1.5 mm, or over the skull, or more than 25 mm from the head whichever side (hair below a bust's open neck); never on the narrow face below the hairline, the brows, or the bust's flat cut. Skin is learnt from the target's cheeks and forehead, judged by colour and by chroma (grey or ash hair is not skin however light); over the crown the test is lenient. Topology on welded positions (a .glb splits vertices at texture seams). Hair grows from the skull outward through faces of like colour (30 mm steps), so a garment the same darkness as the hair is not reached; `hair`, `braid` and `tie` marks on the target force faces in, `not_hair` marks keep them out. Below the jaw (110 mm under the eyes, build 3c) the hair grown there is cut into pieces and each judged whole: a piece under 0.6 of the skull hair's lightness and smooth (texture grain under 2.2: the lightness's spread over 5 texels), or under 0.4 and grain under 2.9, is not hair (dark clothing or a shadow the growth reached through the collar's gradient; dark curls in shadow keep their grain). Labels smoothed, small skin islands closed, the pieces holding seeds or marks kept; the open edge within 12 mm of the head tucked 1 mm under the skin; the scalp found (template skin with hair over it, not below the nape's line nor on the face below the hairline) | faces kept, other pieces, open edges (and how much of each is at the head), the scalp, the hair's thickness over it, hair and skin colours, pictures |
| R2 | `hair.shell` | the generated surface within 30 mm of the scalp set aside and a single smooth sheet over the scalp put in its place, at the hair's own height (build 3c, C3: the hair's outer surface found by marching out along each scalp vertex's normal, up to 70 mm, smoothed; 1.5 mm where no hair lies over it, never the height of hair lying under the scalp; the template's folded skin such as an ear's rim left out; `crown: patches` keeps the smooth generated crown and replaces only the crumpled patches) and collapsed to a quarter of the budget (build 3b, L2: decimating a generated crown's thin, doubled locks folded them into a crumpled lump); the rest welded, smoothed without shrinking (Taubin), collapsed to the rest of the triangle budget (merged on a grid where edge collapse stalls) (named 4,000, principal 5,000, film 6,000: starting values, tuned at the gate), its own texture layout (xatlas) with the hair's colour carried onto it by nearest point, and a direction along the hair at every vertex written as its tangent (by rule until R5) | triangles, texture cover, distance to the split |
| R3 | `hair.flow` | six renders at 1024 (front, left, back, right, two from above), the whole target unlit, only the hair's pixels counted; the direction per pixel by a structure tensor (Sobel gradients, Gaussian window of 3 pixels, normalised by the hair mask). `source: both` also repaints each view as "strands made clear" on the picture.edit ability (FLUX.2 [klein] 4B) and keeps whichever is surer per view (an edit that moved the hair is refused) | per view: hair pixels, coherence, which source was used; a picture per view (hue = direction, brightness = sureness) |
| R4 | `hair.mark` | with no points: the mark views (Polysmith's own renderer, mark.add's cameras). With points: `parting` (a line), `tie[_n]`, `braid[_n]`, `hair[_n]` or `not_hair[_n]` (regions), as mark.add with purpose hair, then lifted. `on: target` marks the target before `hair.split` (which takes them in whatever split it makes); otherwise the split stage | where each mark landed |
| R5 | `hair.field` | the pixel directions cast onto the surface along each camera ray and summed per surface point without sign (d d^T, weighted by coherence squared and facing); filled smoothly where unseen, held away from the parting near it; signed by rule (away from the parting near it, down elsewhere; toward a tie, away beyond it; neighbours decide where the rule cannot); the volume (scalp, two layers between, surface: about ten thousand points, eight neighbours each, joins across the parting cut) solved by conjugate gradients, tied softly to the surface and firmly to leaving the scalp. The shell is written again with the field's directions | points, joins cut, share seen, signs settled by rule, share running down, a picture of the shell coloured by direction |
| R6 | `hair.strands` | seeds spread by area over the scalp (principal 3,000), stepped 2.5 mm at a time along the field (a third of the last step kept), put back on the skin if they would enter the head, stopped where they leave the hair (pushed back under the surface, stopped past its open edge), where they stall, or where they go round in a loop (less than 35% headway over 3 cm: cut back to where the loop began); then a strand wherever no strand passes within 5 mm, traced both ways. Blender hair curves (`hair_curves.blend`) where Blender is reachable, else `hair.curves` / `hair_steps.bat curves` | strands, lengths, how many field points have a strand near, how much they turn per centimetre |
| R7 | `hair.cards` | strands resampled and clustered by shape and by their wave's phase (build 3c, C7: each strand's wave measured along it; a wavy clump's strip follows its medoid strand with 24 segments instead of the mean, which flattens a wave) (k-means, roots counting double; principal 220, fewer for less hair: scaled by the split's area against 0.35 m²); one strip per cluster along its mean strand, as wide as the cluster's spread (85th percentile) but never wider than the tier's limit (principal 18 mm) and half that within 12 mm of the outline or hairline (build 3b, L3), tapering, turned to face out from the head and wound that way; a crossed strip where the cluster is thicker than 0.8 of its width; each cluster's strands, with child hairs beside them, drawn into its tile (cut-out feathered across the tile by strand density, height as a normal map, flow, root to tip; a strand past a narrowed strip's side is left out, not piled on its edge) in the hair's light colour, each strip's and the cap's vertex colour bringing it to the hair's own colour where it lies (streaks and a darker underside kept); tiles clustered again (31 shared) into one atlas (1024 x 2048, tiles 128 x 512); a cap on the scalp (half a millimetre out, a dense tile, its edge faded by vertex colour over 5 mm); the shell two millimetres in. Meshes `Hair` and `HairCards` | cards, crossed, triangles, shared textures, the atlas |
| C7 | `hair.ringlets` | tight curls (the route's library way, build 3c) as ringlets of our own: roots over the scalp 16 mm apart; each ringlet's axis the guide strand nearest its root, carried on downward when short, as long as the target's hair reaches below the root (within 35 mm across), laid on the outside of the shell smoothed into one soft mass (40 rounds) by its own radius, ended where it would come within 22 mm of the face below the hairline; a helicoid ribbon round that axis (radius 6 to 10 mm, pitch 16 to 24 mm, random phase and sense; growing from nothing over 18 mm, tapering), 0.8 of the pitch wide, facing out from its axis; one procedural tile of fine strands and a solid cap tile; the cap on the scalp as hair.cards lays it; a stage shaped like hair.cards', so hair.bones and hair.look follow. `recipe.hair` takes this way for tight curls (`curls: library` keeps the MakeHuman style) | ringlets, lengths, triangles |
| R8 | `hair.bones` | chains from the strands grouped by where their roots sit (principal 8; a tie or braid one each), each chain the member strand nearest the group's mean (the mean itself can pass through the skull), five bones and an end bone each, hanging from a `Head` bone at the skull's middle; every vertex on its two nearest chains (the joints either side), the root zone (within 25 mm of the scalp and in the first fifth of the chain) on the head; a braid's chain runs down the braid's own middle; colliders: the skull's sphere, the neck's capsule, a sphere at each shoulder (from the head's body's LeftArm and RightArm joints when it has a join, else by rule), each shrunk until no chain joint starts inside it; a chain swings only from its first joint 20 mm off the scalp, and all within 25 mm of the scalp follows the head; the shell is wound and its normals turned away from the head. `hair_sway.json` for the engine's spring bones | chains and lengths, bones, colliders |
| R9 | `hair.fallback` | a MakeHuman hairstyle (CC0, in the system assets `fetch.bat` brings: afro01, bob01, bob02, braid01, long01, ponytail01, short01 to short04) put on the head by the base mesh's eye joints onto the fitted eyes (one scale), pushed out of the skull, recoloured to the target's hair | the style, its scale, vertices pushed out |
| C4 | `hair.tiles` | the strips' shared tiles with real hair in them, beside the newest hair.cards (no new stage): `blender` grows hair curves along each tile's own strands (hair.cards' `tile_strands.npz`), children clumped to their guide with frizz and a slight wave, rendered by Cycles with the Principled Hair BSDF (`blender\hair_tiles.py`); `edit` repaints them as strands made clear on picture.edit (an edit that moves the cut-out more than 2 px is refused); `both` makes both and `tiles_side_by_side.png` | tiles, strands, the side-by-side |
| C4, C5 | `hair.look` | on the newest hair.bones (or hair.fallback), shape untouched: the tiles laid on (each tile's own colour times the new tile's light; its cover the cut-out) and the colour moved to the portrait's (CIELAB mean and spread, the spread's change held within half to twice; measured as the portrait's camera sees the hair): the shell's colour map, the atlas, the strips' vertex colours | which tiles, the colour moved from and to |
| — | `hair.route` | by rule: tight curls (the generated hair over the skull crumpled past 32 degrees at the median, build 3c; or strands turning over 35 degrees a centimetre, or flow coherence under 0.25, which the smoothed field rarely shows) go to the library; braids stay solid | the route and why |
| R10 | `hair.gate` | first the numbers by Polysmith's renderer on the very file (hold, build 3c C1, `polysmith\hair\hold.py`: the shell's area over the skull wound toward the head, at most 0.1; spring joints starting inside a collider, none; the crown's drop, the 95th percentile of the shell's movement within 30 mm of the scalp after 60 frames of our own spring step with `hair_sway.json`'s settings, at most 5 mm; bare, build 3c: the head's skin showing where the target has hair, hair lying under the fitted head's skin by up to 30 mm
included, at most 0.25 of the target's hair in the worst view to start; likeness against the portrait too, build 3c C5 and C6, `polysmith\hair\portrait.py`: the hair's colour as the portrait's camera sees it against the portrait hair's, at most 0.10, and its outline against the portrait's hair, at least 0.80, each fail saying which target it was judged against; likeness, build 3b L1, `polysmith\hair\likeness.py`: the hair's outline against the target hair's from the six measuring cameras, each hidden by its head and the target's own body, agreeing within 2 pixels, worst view at least 0.85; mean colour per view within 0.10; the shell over the crown turning at most 25 degrees from its neighbourhood at the 90th percentile; where the target is open behind, neither side counts; scalp showing: only scalp facing the camera, the hairline's 5 mm band left out; strips seen edge-on; overdraw at the 95th percentile; triangles), then the engine's stills (`gate\gate_hair.gd`, `gate\hair_sets\hair.json`): front, three-quarters, profile, behind, from above behind, the hairline close, the head turned 50 degrees each way caught moving and settled, wind (the springs pulled sideways), a moving light, and (build 3c, C2) the crown close from above and a profile against the light; after every engine gate the session reads every still and writes what it saw with `hair.seen` (`seen` in the run's `judged.json`, one line per still; never a verdict); the materials set as a game would and as the delivery contract names (build 3b, L4: cards by alpha hash under temporal anti-aliasing with 16 settle frames, recorded in the result's `draw`; shell and cards both sides; roughness 0.65, anisotropy 0.3 on the shell and 0.35 on the strips to start, from the set's `draw`; the vertex colour's alpha multiplied in); spring bones built from `hair_sway.json` | numbers and their fails, springs made, materials as loaded, stills |
| — | `recipe.hair` | split, shell, flow, field, strands, cards, bones, (tiles where Blender is reachable,) look in order (fallback fitted to the target's outline, then look, instead of cards to look when the route says library); then mends before failing (build 3b, L5; `mend: false` skips): a shell over its limit made again below it, scalp showing past its limit strands again with half as many seeds more (once), and a hair failing likeness tried in the library fitted to the target's outline, kept only if it does better, else rolled back (moved, not deleted) and the made hair fails likeness by name; `gate: true` ends with hair.gate | each step |

Solid structures: a `braid` mark keeps strands from seeding under it (it stays shell) and gives it its own chain. A
`tie` mark makes hair on the head run toward it and hair in it run away.

## What the hair's .glb carries

- `Hair`: the shell (or, at the cards level, the shell two millimetres in), opaque and two-sided (a lock's underside
  faces the head; its winding is made consistent piece by piece, each piece turned to face away), its colour map, a
  tangent at every vertex along the hair. The material declares `KHR_materials_anisotropy` and, in its extras, how the engine should set
  it (anisotropy on, the direction from the tangent).
- `HairCards`: the strips and the cap in one mesh, one material: the atlas (colour with cut-out in alpha, a normal map),
  `alphaMode` MASK in the file (the engine draws it with alpha hash), both sides, tangents along each strip, vertex
  colour (its alpha fades the cap at the hairline). `hair_flow.png` beside the model: the direction in each tile (R, G)
  and root to tip (B).
- From `hair.bones`: a skin with a `Head` bone (to hang under the body's head bone: `hair_sway.json` names it) and the
  chains; `hair_sway.json` beside it.

## Where it stands

2026-12-11, build 3c (see its Done note in the plan for the details). By Polysmith's renderer, on the three subjects:
every hold number and likeness against the generated model pass (worst outlines 0.98, 0.97 and 0.93; crowns 6, 8 and 13
degrees at the 90th percentile); against the portrait, the first and the wavy subject pass (0.95 and 0.83), the braided
fails its outline at 0.69, mostly the measure's own fault (the portrait camera fitted from landmarks sits about 16 px
off; the mask takes in a shadow on the backdrop). The portrait's colour is reached on all three (0.001 to 0.003). The
waves: the strands themselves carry little of them (median amplitude 1.2 to 2.2 mm); the strips keep about 85% of it.
The engine's stills after build 3c: see the Done note.

2026-12-12, after the engine and build 2d's skull, by the stills: the first subject good from front and sides (a seam
down the crown, faint pale blotches, flat panels swinging out at the shoulders in wind); the braided subject's front
hairline ragged, its hair grey-green beside a golden braid; the wavy subject bare from the forehead over the left of the
crown (the scalp stopped short where her generated model paints the hair in skin-like highlights: the portrait is now a
second witness to the scalp, not yet seen in the engine); the curl subject's ringlets right from the front, the shell's
smooth dome showing on top and at the sides. `bare` no longer judges a view where the target has almost no hair.

### C4's choice: the tiles

**Blender** (`hair.tiles source blender`, `LOOK_TILES` in `ops_hair.py`). Side by side on the first subject
(`tiles_side_by_side.png` in its cards stage: as made, Blender, picture.edit): the Blender tiles are hair, smooth curves
along each tile's own strands, clumped and shaded strand by strand, and in the engine the strips show strands where they
showed streaks. The picture.edit tiles look like the tiles as made: with the cut-out held to 2 px the edit can only shade
the strokes already drawn (one tile of 31 was refused for moving its cut-out 3 px). Known flaw: a few children that
leave a narrowed strip's side draw short sideways lines near the tip.

## Methods and licences

Written here, each with its ledger entry: `polysmith_hair_split`, `polysmith_hair_shell`, `polysmith_hair_flow`,
`polysmith_hair_likeness`, `polysmith_hair_hold`, `polysmith_hair_portrait`, `polysmith_hair_look`,
`polysmith_hair_field`, `polysmith_hair_strands`, `polysmith_hair_cards`, `polysmith_hair_bones`, `polysmith_hair_fallback`.
The strand method's outline is arXiv 2608.13679 (`strand_method_2608_13679`, patent look recorded); its pieces come from
the older published work (structure tensor 1987; orientation fields and strand growing 2004, 2012, 2013). The search
recorded on `polysmith_hair_field` turned up two US patents claiming single-view image hair modelling (US 9,792,725 B2,
US 9,367,940 B2): recorded, not judged; the owner decides. Tools: `xatlas`, `blender`, `godot`, `makehuman_assets`, and for
`source: both` the picture.edit models (`flux2_klein_4b`, `qwen3_4b`, `flux2_vae`).

## Build F (block F)

- **A full head of hair is hair** (`split.cranium_hair`): when the portrait shows hair over at least half of the cranium
  it sees, the cranium above a standard hairline is scalp and the generated model's own surface over it is hair,
  whatever colour it was painted; those faces' texels take the colour of the nearest hair texel. The portrait only
  takes scalp away, where it looks straight at the head inside the face's landmarks and sees skin.
- **Bare against the portrait** (`likeness`): the head's skin showing where the portrait has hair, above the eyes, from
  the portrait's own camera (its error given away), limit 0.15. On the old stills it fails the wavy subject (0.28) and
  the braided subject's hairline (0.18) by name and passes the first subject. The wavy subject's new chain on the
  processor comes to 0.22: better, still failing.
- **Long panels** (`bones`): a chain longer than 0.18 m is stiffer and slower by its length and swings from its second
  joint at least.
- **Ringlets**: 10 mm apart on the crown (farthest point, by height), short there (60 mm), the shell under them darker
  and matt. On the processor the curl subject's crown drops 5.8 mm under its springs (limit 5): not yet traced.
- Not done: the hairline's short strips (F2), the parting seam and its sheen (F3), the ringlet tile rendered in Blender
  and the grey flecks traced (F4), the strand-first principal route (F5).

### Build F, continued (the same day)

- **The hairline (F2)**: short fine strips along the cap's edge (one every 4.5 mm, 8 to 16 mm long, narrowing to the
  tip, lying on the skin over the cap's feathered edge; left out where the strips already lie thick), in `hair.cards`
  and `hair.ringlets`. The portrait now witnesses scalp at the temples (beside the eyes, past the brows' ends, from
  5 mm above the eyes) and on the forehead above the brows. The cranium is forced to hair only on the generated model's
  outermost surface there.
- **Fewer strips when they pile up**: `hair.cards` estimates the Hair set's overdraw itself (the same count the gate
  makes: 11 on an earlier first-subject hair, as the gate said) and makes the strips again, fewer, while it would be
  over the set's limit.
- **Thick hair holds at the crown**: the zone that follows the head alone grows with the hair's thickness over the
  scalp (the curl subject: 26 mm), so curls do not swing off the dome.
- **Ringlet tile from real hair (F4)**: `hair.ringlets` writes its tile's strands, `hair.tiles` renders them in Blender
  and `hair.look` lays them on; `recipe.hair` runs the tiles for ringlets too.
- **The route by tier (F5)**: `hair.route` sends a principal (or film) person strand first: `recipe.hair` grows the
  full groom (twice the tier's strands), makes Blender's curves of it where Blender is, then the strips cut from it
  and their tiles rendered from it. Lower tiers keep the strips from the guide strands. Tight curls still go to
  ringlets; a hair still failing likeness after mending goes to the fitted library style, as before.
- On the processor: the wavy subject passes every number (bare against the portrait 0.138, limit 0.15; overdraw 15);
  the braided subject's hairline bare 0.032 (was 0.176), only the camera-dominated outline left (0.70); the curl
  subject passes but for the outline (0.67). The first subject's numbers did not finish inside the processor's time.
- Not done: the parting seam (F3: not seen in Polysmith's own pictures, so not traced), the grey flecks on the curl
  subject's face (thought to be the old procedural tile's sparse lines; the Blender tile replaces it).

## Build R, block R4 (2026-12-12)

### The reads (R0.7), in `polysmith\hair\reads.py`, run by `hair.gate` after its other numbers

| Read | What fails | Limit (`gate\hair_sets\hair.json` `reads`, defaults in the module) |
|---|---|---|
| outline by shell | the share of the hair's outline (a 4-pixel band inside its silhouette, six views) whose nearest solid surface is the shell (`Hair`) and not a strip: a helmet | 0.15 in the worst view |
| flat panels | a connected piece standing over 15 mm off the skull, its normals within 14 degrees of one direction, over 12 cm2 and over 30 mm wide (area over length, so a strip waving in its own plane keeps a strip's width) | none |
| hairline a comb | the short strips at the hairline (a root within 4 mm of the scalp's edge, no longer than 18 mm): their lengths varying less than 0.30 and neighbours lying within 12 degrees of parallel | judged when there are 10 or more |
| crown | from straight above the crown (70 mm round its highest point): a line of depth steps over 4 mm longer than 30 mm; a sheet's open edge, or a colour seam of the shell's texture differing by over 10 (CIELAB), longer than 25 mm | as said |
| chalk head | the head under the hair near white and grey, or over 20 (CIELAB) from the subject's own skin as the split measured it: the set fails before the hair is judged, unless `flat_skin_tone` draws the head in that skin tone (said in the run's notes) | as said |
| stills | R0.2 on every still: block R0's shared measure (`polysmith\look\picture.py`) | its own limits |

On the four subjects' stills of run `20261212-055153`: all four fail outline by shell (0.84, 0.75, 0.68, 0.48) and
the comb; the first and the curl subject fail flat panels; the curl subject fails the crown step and the sheet edge;
the wavy subject fails the colour seam; the three heads without skin fail chalk and R0.2 clipped white. The first
subject's crack along the crown fails none of the crown reads: its file has no depth step, open edge, colour seam,
reversed winding or normal split there; it shows only in the engine, and is gone with the shell.

### The principal route (R4.1 to R4.4)

- **Under the strips only a dark matt cap** (`hair.cards under: inner`, the default for principal and film): the
  scalp lifted 1.5 mm, held 8 mm back from the hairline, the hair's colour times 0.6, roughness 1, no sheen (its
  material is `HairInnerCap`; `hair.look` leaves it as it is; the gate draws it matt). No piece of the generated
  surface is kept but a marked braid (`keep_solid`, faces within 6 mm of the braid mark). At 6 mm it hid the strips'
  lower halves; at 0.25 mm it fought the skin for depth and the scalp showed through: 1.5 mm is under every strip.
  Strips over it keep their full width at the outline; the strips' own cap takes the hair's colour (times 0.8).
- **The hairline** (`hairline_strips natural`): roots spaced 2.6 mm times 0.35 to 1.8, lengths lognormal (median
  8 mm), turned in the skin's plane by a normal angle (sd 22 degrees), widths 1.0 to 2.6 mm, the roots' depth behind
  the edge rising over 10 mm, an eighth a little ahead. Lower tiers keep the comb (untouched).
- **Tiles**: `hair.tiles` grows 64 hairs round each guide for principal (80 film; 30 below).
- **Curls** (`recipe.hair curls: groom`, the default for principal; `hair.cards curl: true`): every strip crossed,
  `curl.json` beside the tiles, and Blender coils each tile hair round its own path (radius 0.16 of a tile's width,
  9 turns along it). Ringlets and the library style stay as the fallbacks.
- **Shadows**: in the gate the strips cast their shadow through a twin with a hard cut-out at 0.75; the hashed strips
  cast none (the flecks). The kit's hair shader is not changed here: the delivery should do the same.
- **The delivery** (`person.deliver`) takes the newest hair asset for the head with a finished look, bones or
  library stage.
- **The scalp grows hair** (`hair.strands`): an 8 mm layer over the scalp counts as hair where the generated model has
  no hair surface, so every part of the fitted scalp seeds strands that live (the first subject: 1,263 to 5,946 from
  6,000 seeds).
- **The groom baked onto the cap** (`hair.cards bake`, on by default for the inner cap): its own texture layout, each
  texel the nearest strand's hair line along its direction; `hair.look` moves it to the portrait's colour.
- **Overdraw**: the Hair set's limit is 22 (raised from 16 at the owner's word for principal strand-first hair).
- **Layers** (2026-12-13, over the inner cap): every strip's root narrows to a fifth of its width over its first 15%; a
  base layer of wide strips lying flat 1 mm over the scalp along the roots' flow (about 70 for a full head, on the
  densest tile); about 40 thin flyaways a little off the outline. `hair.cards layers: false` and `root_fade` change it.
- **Curls**: tiles' coils 0.35 of a tile wide, 5 turns; each curl strip's spine wound round its own path (4 mm radius,
  30 mm pitch), resampled to six points a turn (`cards.CURL_POINTS_PER_TURN`; with the strip's own 12 segments a turn
  had about two points and drew a zigzag). About twice the curl strips' triangles.
- **Tiles carried over**: a cut whose tiles' strands are byte-identical to the last cut's takes its rendered tiles.
- **Shadows in the gate**: the hair set's lights blur 2.0; the strips' hard-cut-out shadow twin cuts at 0.9.
- **Drape and curtain** (`cards.temple_drape`, `where="temple"` or `"nape"`): strips from the scalp's edge lying on the
  skin 1 to 2 mm over it, at the temples down and back, at the nape straight down as long as the generated model has
  hair behind that point (within 15 mm sideways, up to 120 mm back: a full head's nape lies 20 to 60 mm inside its
  hair, so "hair near" never passed there). Roots at least a step apart in a straight line (the hairline zigzags).
  The scalp's edge is the loop that spans the head widest.
- **Base layer** 2.1 mm over the scalp: over the inner cap (1.5) and under the lifted strips (2.6). At 1.0 every base
  strip lay under the cap and none was seen.
- **Jaw**: short strips hanging in front of and below the jaw, and strips of any length that bend more than 150 degrees
  there (knots), are left out.
- **Crown** (`cards.CrownField`): strips laid within 1 mm of the strips' blurred height over the crown (scaled by the
  slope), base and inner cap raised to 1.5 and 2.5 mm under it, the cap's lift smoothed on the welded cap. Not for curl
  cuts; the gate judges a curl cut's crown by its coil's diameter and closes holes narrower than a coil.

## Build Q (2026-12-14)

The hair is cut from the likeness target laid on the fitted head (`hair.common.target_onto_fit`: one similarity on the face points; a head fitted to its portrait is not the generated model's size). The split reads the skin's colour at the target's own cheek and forehead points, and likeness is measured against the target so placed. `hair.new` takes `fit_stage`. `recipe.hair` with `mend: false` skips the library route.

## Build Q2 (2026-12-14)

`hair.split` takes `temples`: `as_made` (the default) or `even`, which makes the scalp the same on both sides (the
mirror twin of a scalp point is scalp too where hair may grow); `recipe.hair` passes it on. Tried on the first
subject for a bare notch over one temple: it did not mend it (the temple drew as bare as before) and the run was
taken back. It is kept as an option, off.
