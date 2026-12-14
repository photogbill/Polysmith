# Polysmith build plan

*Written 2026-12-10. This is the specification that numbered builds are cut from. Nothing here is built yet.
The research behind every choice, with the licence of each tool as it was read and where, is in
`RESEARCH_LEDGER.md` beside this file. Read both before starting a build.*

Polysmith makes 3D characters and objects that a commercial game can ship. It is a free tool with its own
window, and every function it has can also be driven by an assistant through a connector (MCP).

---

## 1. What Polysmith is, and what it is not

**It is** a production line for game-ready 3D: a person's head, hair, hands and body; props, furniture,
vehicles and building pieces. It takes a picture or a rough generated model at one end and gives a model at
the other end that a game engine loads and that holds up in a close-up.

**It is not** a picture generator, a level editor, an approval system or a game. In a setup that also runs
RPG_Forge:

| Job | Owner |
|---|---|
| Pictures of people and things | RPG_Forge |
| The list of what a game needs, the queue, around-the-clock runs | RPG_Forge |
| Approve, deliver into a game, the licence record of what shipped | RPG_Forge |
| Everyday props made in bulk from pictures | RPG_Forge (as now) |
| People of the named and principal tiers; hero props; finishing any model to a tier | **Polysmith** |
| Judging whether a model is good | **Polysmith's gate, in the game engine** |

Polysmith must also work alone, for someone who has no RPG_Forge. Three ways in, each complete by itself:

- **A picture and any ComfyUI** (a portable install, the Desktop app, another computer on the network, or
  Comfy's cloud): Polysmith makes the model and writes it to a folder.
- **A model from anywhere and no ComfyUI at all:** Polysmith finishes it, fits a head, makes hair, grafts
  hands, and judges it. Only generation and the optional picture steps need a ComfyUI.
- **Their own workflow:** someone with a favourite node pack or a low-memory setup plugs their own ComfyUI
  workflow into any generative step.

### The rules it is built to

1. **Commercial-clean by construction.** Every tool, model and template that touches an asset is in the
   licence ledger. An asset whose history includes anything not marked commercial-OK cannot be exported for
   a game. Go by the licence a tool states at its source; record what was read, where and when.
2. **The game engine is the judge.** A model is not good because Blender shows it well. It passes when the
   game engine, with the game's lights, shows it well in the poses that break models.
3. **Templates where people look, generation everywhere else.** Faces, eyes, mouths and hands use clean
   pre-made topology that already deforms properly. Generation supplies likeness, clothing, hair shape,
   props.
4. **The assistant never moves single vertices.** It calls named operations with named parameters and looks
   at renders. One recorded escape hatch runs a script.
5. **Nothing is lost.** Every changing step makes a checkpoint first. Anything that would be deleted is moved.
6. **One job on the graphics card at a time,** and the card is shared with whatever else uses it.
7. **Everything on the work drive.** No data, cache or log under C:\ or a user-profile folder by default.
8. **Everything is logged,** each run in its own folder with its command, full output and result.
9. **One .bat does a whole job.** Anything needing Linux is wrapped so it is still one .bat.
10. **Tests use the real thing.** No stand-in figures. Quick tests during builds; long suites are run by
    the owner.
11. **Windows first, Mac not ruled out.** No design choice may make a Mac version impossible.
12. **It works with what a person already has.** No second copy of anything they run already, no fixed
    ports or paths, no account. Every missing piece is named with the exact fix, and nothing is downloaded
    or installed without a yes.

---

## 2. How it is put together

```
  window (browser)        assistant (MCP)          command line / .bat
        \                      |                        /
         +---------------- the service -----------------+
                               |
        project store · stage graph · checkpoints · licence ledger · job queue
                               |
      +-----------+------------+-------------+--------------+
      |           |            |             |              |
   Blender     geometry     ComfyUI       face/hand       the gate
   (program)   (numpy,      client        landmarks       (headless
   + scripts   scipy)       (generation,  (MediaPipe,     game engine
               wrap, hair   rigging)      processor)      project)
```

- **The service** is one Python program. The window, the connector and the command line are three faces of
  it, so a person and an assistant always see the same state.
- **Blender is run as a program** with Polysmith's scripts (`--background --factory-startup`, or one named
  add-on profile for a run). Blender 5.3 is the version on the build machine; scripts must also run on 4.2.
- **Geometry that Blender does not do well** (template wrapping, hair flow fields, strand tracing, card
  fitting, weight smoothing) is Polysmith's own code in numpy and scipy. Write a native extension only for a
  step measured to be too slow.
- **Heavy models stay in ComfyUI.** Polysmith never loads a generative model itself. Its own Python
  environment stays small: numpy, scipy, Pillow, trimesh, mediapipe, xatlas, coacd, a glTF reader. No PyTorch
  in the base install. How it finds and uses a ComfyUI is the next part.
- **The gate** is a small game-engine project inside the repository (Godot 4.x, Forward+). Run by Polysmith with no
  one at it, it reads a model, poses it, lights it with a named light preset and writes stills. See section 9.
  *(Corrected in Phase 1: the engine's headless mode has no renderer and cannot write stills, so a gate run opens a
  small window for the seconds it takes. The model is read at run time, so nothing is imported into the project.)*

### Connecting to ComfyUI: any install, or none

Polysmith speaks only ComfyUI's own published interface (`/system_stats`, `/object_info`, `/models/<folder>`,
`/upload/image`, `/prompt`, `/history/<id>`, `/view`, and the websocket for progress). Nothing in it assumes
where ComfyUI lives, which port it uses, or that it shares a disk with Polysmith.

**Connections.** Settings hold a list of connections. Each has a name, an address, and optionally: a key
sent as a header (for a hosted service), the folder ComfyUI saves into (only if it is on this computer; it
saves a download), a command that starts it (so a .bat can bring it up), and a lock file.

| Kind | Address | Notes |
|---|---|---|
| Portable or manual install | `http://127.0.0.1:8188` by default | found automatically |
| Desktop app | `http://127.0.0.1:8000` by default | found automatically |
| Another computer | whatever its owner started it on (`--listen`) | typed in once |
| Comfy Cloud | `https://cloud.comfy.org`, key in the `X-API-Key` header, routes under `/api` | needs a subscription; its interface is marked experimental by its makers; no custom node packs. Planned, untested. |

**Finding it.** On first run, and from the window's Connect page, Polysmith tries the two default addresses
and any the person adds, and shows what answered: version, graphics card, memory.

**Abilities, not installs.** Each thing Polysmith can ask a ComfyUI to do is an *ability* with a short
declaration: the node types it needs, the model files it needs and the folder each belongs in, and the
smallest graphics memory it has been proven on.

| Ability | Used by | Needs |
|---|---|---|
| `generate.trellis2` | `generate.model` | ComfyUI 0.34.0 or later (the built-in nodes); the TRELLIS.2 model and its two VAE files; the DINOv3+NAF encoder file; the background-removal model |
| `generate.pixal3d` | `generate.model` | the same nodes; the Pixal3D model, the two VAE files, the encoder file and the MoGe-2 file (no background removal) |
| `picture.edit` | `hair.flow` (optional) | any picture-editing model the connection has |
| `texture.upscale` | `mesh.texture_up` (optional) | any upscale model |
| `rig.person`, `rig.thing` | `body.rig` | a rigging node pack (see below) |
| `picture.delight` | `mesh.delight` (optional) | a model that splits a picture into base colour, roughness and metal (Marigold's appearance model is the first to test) |
| `picture.segment` | `mark.parts` (optional) | a segmentation model that takes part names in words |
| `texture.repaint` | `mesh.repaint` (optional) | a repaint workflow that takes a mesh's views and one reference picture |

The last three ship no workflow until one has been tested and its licence read. Until then every stage they
serve has a route that needs none.

*(Corrected in Phase 0: the encoder and MoGe-2 files were missing from this table. The two generation abilities now read
the files they need from the shipped template's own loader nodes, pruned to the model's side of its switch, so the list
cannot drift from the workflow.)*

Polysmith reads `/object_info` and `/models/<folder>` and marks each ability on each connection **ready**,
**nearly** (with the exact gap: "update ComfyUI", "this file is missing; it goes in `models/vae`; get it
here") or **not here**. An ability is routed to the first connection that is ready for it, so generation can
be on one ComfyUI and rigging on another, or all on one.

**Workflows.** Each ability ships with a workflow in ComfyUI's API format plus a small map saying which
node fields are the picture, the seed, the resolution, the triangle and texture budget, and which node's
file is the result. The shipped generation workflow is built from ComfyUI's own image-to-3D template and
checked against what the running ComfyUI says its nodes take, so it follows whatever version is installed
(the forge's `template.py` does this today).

**Bring your own workflow.** A person can replace any ability's workflow with their own: build it in
ComfyUI, export it in API format, and give the input and output nodes the titles Polysmith looks for
(`POLYSMITH_IMAGE`, `POLYSMITH_SEED`, `POLYSMITH_OUT_MODEL` and so on). That is the door for community node
packs, quantised low-memory models, or a generator that does not exist yet. A workflow brought this way
enters the licence ledger as `unread` until its owner says what is in it: some community TRELLIS.2 packs
still use the two NVIDIA libraries that are not for commercial use, and Polysmith says so when it sees their
nodes.

**Model files.** `comfy.models` lists every file an ability needs, its size, the folder it belongs in and
where it is published. If ComfyUI is on this computer and the person has given its folder, Polysmith offers
to fetch the files into place; otherwise it gives the list to copy. It never fetches without a yes.

**Sharing the card politely.** ComfyUI runs one job at a time from its own queue. Polysmith sends one job
per connection at a time, looks at the queue first, and by default waits while someone else's jobs are in
it. After a heavy job it asks ComfyUI to free its memory when the setting says so. An out-of-memory answer
is recognised from ComfyUI's own words and is never simply retried: the job steps down by rule or goes to
the processor lane. Memory read from `/system_stats` picks a starting preset; only 16 GB at 1024 is proven
so far, and the smaller presets are marked untested until someone runs them.

**The lock file (optional).** Where another program on the same computer also drives the card, both can
honour one lock file. With RPG_Forge that is `<forge>\out\3d\_card.lock` (holder, since, heartbeat; a holder
that stops beating is taken over); copy the protocol from `forge/threed/cardlock.py` exactly.

**Rigging.** A rigger is one more ability, and a rigged file from anywhere is accepted:

- a ComfyUI that has a rigging node pack (the setup this plan was written on runs a second ComfyUI for it,
  so nothing installed for rigging can break the first);
- `rig_install.bat`, later: builds that second ComfyUI for someone who wants it, carrying the fixes the
  forge's installer already learned, with every download kept on the work drive;
- or no rigger at all: the person brings a rigged model from any tool and `body.rig` takes it from the
  step where our own mesh is put back.

**No ComfyUI.** Every stage that is not generative runs without one. The window says plainly which stages
are switched off and what would switch them on.

### Marks: looking instead of training

Many steps need a judgement that a trained network usually supplies: where the hair parts, where a door
hinges, which triangles are the sleeve. Polysmith takes that judgement from whoever is looking (an
assistant through the connector, or a person in the window) and keeps the geometry in its own code. Every
model trained on 3D shapes that this removes is one licence fewer to depend on, and the marks get better
whenever the one looking does.

A **mark** is a point, a line, a region or a named part, given on a named render of an asset and cast back
onto its surface. Marks live in the asset's record, are drawn over any `polysmith_look`, and can be moved by
a person.

| Operation | What it does |
|---|---|
| `mark.views` | the standard renders for marking (six sides, plus any close view asked for), each saved with its camera |
| `mark.add` | points, a line, a painted region or a box on one view, with a name and a purpose |
| `mark.lift` | casts marks onto the mesh by ray from the saved camera. Where several views mark the same thing, each triangle takes the majority; triangles no view saw take their neighbours'; disagreement is reported, not hidden |
| `mark.parts` | part names go in. With the `picture.segment` ability, each view is masked by name and the masks are lifted and voted; without it, the one looking paints the regions. Either way the result is a named part for every triangle |
| `mark.list`, `mark.clear` | what is marked on an asset; remove by name |

Who uses marks:

| Stage | The mark |
|---|---|
| the hair lab (`hair.mark` is these marks with a hair purpose) | parting line, tied and braided regions |
| `mesh.split_part` | the cut |
| `mesh.articulate` | the hinge line or slide direction, and how far it opens |
| `mesh.uv` | seams, and one chart group per marked part |
| `mesh.retopo` | edge loops that must be kept |
| `head.join` | the collar line, when the skeleton's guess is wrong |
| `body.weights_transfer` | which regions are loose clothing |
| the gate | where a defect is, so the fix goes to the right place |

The lifting is written here from published ideas (rendering a mesh from many sides, masking each picture,
then casting and voting; see the ledger). No code is taken.

### Folders

```
Polysmith\
  polysmith\            the service (core, ops, mcp, web)
  workflows\            one ComfyUI workflow and its field map per ability
  blender\              scripts run inside Blender
  gate\                 the game-engine project that judges models
  templates\            template heads, hands, eyes, teeth (each with its licence file)
  docs\                 this plan, the ledger, one page per stage
  tests\                quick tests only
  work\                 every asset's folder (git-ignored)
  logs\                 one log a day and one folder a run (git-ignored)
  local\                settings for this computer, downloaded tools (git-ignored)
  tools\                small helpers the .bat files call (not double-clicked)
  *.bat                 install, start, stop, doctor, mcp_setup, one per whole job
```

*(Phase 0)* A template folder keeps its `SOURCE.json` (what to fetch, pinned, from where, under which ledger key) and its
licence file in git; the fetched files themselves (`templates\<name>\files\`) are git-ignored and `fetch.bat` brings them
on any computer, checking each file's size and hash. The shipped ComfyUI template is in `workflows\_comfy_templates\`
with its MIT licence beside it; each ability's field map is `workflows\<ability>\map.json`.

`work\<asset id>\` holds `asset.json` (the record), `in\` (what it was made from), `stages\<n>_<stage>\`
(each stage's output and its run folder), `checkpoints\`, `gate\` (stills and measurements) and `out\`
(what is handed on).

### The asset record

`asset.json` carries: id, kind (`prop`, `piece`, `vehicle`, `creature`, `person`), tier, real size in
metres, the sources (pictures with their own provenance), every stage run (operation, parameters, tool keys,
input and output hashes, who ran it, when), the checkpoints, the gate's last result, and the licence line
for every tool key. The exported model gets a `.prov.json` beside it in the same form RPG_Forge already
reads.

### Tiers

| Tier | Seen | People | Things |
|---|---|---|---|
| crowd | far, many at once | shared body, small head, no face shapes | one low level of detail |
| named | normal play distance | own head (gameplay level), key shapes, shell hair | game-ready, collision |
| principal | play and close-ups | gameplay level **and** close-up level from one source | hero finish |
| film | a camera a metre away | close-up level, full shapes, hair cards | hero finish, highest textures |

Starting budgets, to be tuned at the gate and never treated as fixed:

| | gameplay | close-up |
|---|---|---|
| Head triangles | about 6,000 | about 30,000 |
| Head texture | 1024 | 2048 (its own sheet, or half of a 4096 atlas) |
| Face shapes | about 14 (blinks, jaw, smile, brows, a few visemes) | 52 ARKit names + 15 visemes |
| Hair | smoothed shell | shell + cards + sway bones |
| Body triangles | about 25,000 | about 60,000 |
| Hand triangles (each) | about 1,500 | about 6,000 |

---

## 3. What already exists and is reused

RPG_Forge's 3D side is proven on hundreds of models. Polysmith copies its proven scripts (both are the same
owner's; MIT code may go into a GPL program) and does not rewrite them from nothing.

| From the forge | Becomes in Polysmith | Note |
|---|---|---|
| `threed/template.py` | the ComfyUI client | builds the request from ComfyUI's own image-to-3D template |
| `threed/cardlock.py` | the card lock | same file, same protocol |
| `threed/blender/tidy_model.py` | `mesh.tidy` | weld, scraps, real size, floor |
| `threed/mend.py`, `checks.py` | `mesh.mend`, the measurements | crumbs, near pieces, level, loose pieces |
| `threed/blender/join_head.py` | the start of `head.join` | collar from the skeleton's neck and head bones |
| `threed/blender/keep_surface_after_rig.py` | part of `body.rig` | the rigger re-orders the mesh and smears UVs; keep our mesh, take its skeleton and weights |
| `threed/face_paint.py` | part of `head.bake` | a picture projected onto a texture, feathered by facing |
| `threed/blender/fit_motions.py` | `body.motions` | a CC0 motion library fitted to a Mixamo-named skeleton |
| `threed/skinned.py` | the gate's processor-side checks | plays a skinned .glb with numpy |
| `threed/licences.py` | the ledger | same idea, wider |
| `blenderrun.py` + `profiles.json` | Blender runs | one add-on profile per run |

Lessons the forge already paid for, which every build must keep:

- The body's face shares one texture sheet with the whole figure, so it gets a few hundred pixels. A head
  needs its own budget.
- A rigger that goes through FBX re-orders and re-splits the mesh. Never trust its mesh; carry its skeleton
  and weights back onto ours by nearest surface.
- One material and one texture sheet survive a rigger. Bake an atlas before rigging, giving the head far
  more of the sheet than its size.
- Long hair hides the neck: find the collar from the skeleton, not from the silhouette.
- A join that stops short leaves a pale band under the jaw. The head's neck must reach into the collar.
- The game engine's automatic levels of detail damage skinned meshes. Ship explicit levels.

---

## 4. The object lane

Everyday props keep coming from the forge. Polysmith's object lane does two things: it **finishes** a model
(from the forge, from a library, or generated here) to a tier, and it can **generate** one itself so that it
is useful alone.

| # | Stage | Operation | What it does | Tools |
|---|---|---|---|---|
| O1 | Take in | `asset.new` | a picture, or a model (.glb, .fbx, .obj, .blend); real size; kind; tier | — |
| O2 | Generate | `generate.model` | picture to model through ComfyUI's own nodes; out-of-memory goes to the processor lane, never a retry loop | TRELLIS.2 (things), Pixal3D (buildings) |
| O3 | Tidy | `mesh.tidy` | weld seams, remove scraps, real metres, stand on the floor, face the front | Blender |
| O4 | Mend | `mesh.mend` | crumbs off, near pieces closed, which way is up proposed; a real loose part is never touched | own code |
| O5 | Measure | `mesh.measure` | triangles, pieces, non-manifold edges, thin walls, level, texel density, material sanity (metal that is not metal, glass) | own code, 3D Print Toolbox |
| O6 | Retopology (hero only) | `mesh.retopo` | quads that follow sharp edges and seams; try in order and keep the best by measure | QuadWild-BiMDF / QRemeshify, QuadLoom, Blender's remesher |
| O7 | UV | `mesh.uv` | new UVs where the generated ones are shattered; where parts are marked, one chart group per part before any finer cutting; texel density by tier | Blender, xatlas |
| O8 | Bake | `mesh.bake` | colour, normal, roughness, metal, occlusion from the source model onto the new UVs | Blender (Cycles) |
| O9 | Texture finish | `mesh.texture_up` | upscale maps; lay real-material detail under the colour | the forge's upscale job, CC0 material sets |
| O10 | Levels of detail | `mesh.lod` | explicit levels by tier, silhouette kept | meshoptimizer, Blender decimate |
| O11 | Collision | `mesh.collision` | a box, capsule or cylinder when one fits within tolerance; else a few convex hulls; buildings keep a triangle mesh for static use | own fit, CoACD |
| O12 | Parts that move | `mesh.split_part` | cut a door, lid, wheel or handle off as its own piece with a pivot and a named socket | Blender; assistant marks the cut on a render |
| O13 | Gate | `gate.run` | turntable in the game's light beside a 1.8 m figure, collision drawn over it, every level of detail shown | the gate |
| O14 | Hand on | `asset.export`, `forge.handoff` | .glb, .prov.json, collision, an import preset | — |
| O15 | Clean colour | `mesh.delight` | take painted-in highlights and shadows out of the colour map, so the game's light is the only light; fill roughness and metal where they are missing | the `picture.delight` ability, run on the source picture or on rendered views and baked back |
| O16 | Repaint | `mesh.repaint` | repaint a mesh that already exists from one reference picture, all sides in one pass, baked to its UVs: soft backs and sides made sharp; outfit and colour variants of one model | the `texture.repaint` ability |
| O17 | Joints for parts | `mesh.articulate` | for each moving part: hinge or slide, its axis, how far it goes; written as a pivot node and a small limits record | marks first; a learned model (PAct) to test |

Notes:

- O6 to O8 run only for the hero finish. A crate seen from three metres keeps its generated mesh.
- O12 is deliberately simple first: the assistant looks at a render, names the part and gives a cutting
  plane or a painted mask; the script cuts, caps the hole and sets the pivot. `mark.parts` (section 2) finds whole parts by name
  without a model trained on 3D shapes, and O17 gives each part its joint.
- O15 and O16 come after the bake (O8) and before the texture finish (O9). O15 runs only where the colour
  map carries painted-in light; maps that are already clean skip it. Splitting one picture this way is done
  view by view, so views can disagree: on a whole model, bake the views together and blend by facing, and
  judge the result at the gate under a moving light.
- Shape keys do not survive a remesh. On anything that will have shapes, retopology happens before them.

*(Corrected in Phase 5.)* O8's bake is Polysmith's own (numpy): each texel of the new layout takes the nearest point of
the source's surface, and the normal map is written in a tangent frame that is stored in the file, so the engine reads it
as it was made; no Blender is needed, and occlusion is carried from the source's own map, not computed. O10: the Python
wrapper of meshoptimizer is published as source only, which needs a C++ compiler on Windows, so where it is not installed
the levels come from Blender's Decimate. O6: QRemeshify and QuadLoom are add-ons, and Polysmith's Blender runs with its own
user folders under `local\`, where neither is installed; until one is, Blender's own Quadriflow (on the surface, and on a
voxel remesh of it) is what runs. O4 (`mesh.mend`) was in no phase's list; it is built in Phase 5, since the gate sends a
hole or a floating piece back to it.

**Done when:** a generated chair, a found vehicle and a building piece each go from take-in to a gate
pass at their tier with no hand edit, and the same three run from the connector alone.

---

## 5. The character lane

A person is assembled from parts, each made the way that suits it.

```
 portrait(s) ──> generated head ──┐
                                  ├─> HEAD: template wrapped to the likeness, baked, eyes, mouth, shapes
 template head ───────────────────┘                     │
 generated head's hair ──> HAIR LAB ──> shell / cards / sway bones
 body picture ──> generated body ──> tidy ──> HANDS grafted ──┐
                                                             ├─> join ──> atlas ──> rig ──> weights ──> motions ──> levels ──> gate
 template hands ─────────────────────────────────────────────┘
```

### 5.1 The head

The generated head is only a **likeness target**. The mesh that ships is a template with proper edge loops
round the eyes and mouth, sockets, eyeballs, teeth, a tongue and ready-made expression shapes.

| # | Stage | Operation | What it does |
|---|---|---|---|
| H1 | Likeness target | `generate.model` | head-and-shoulders portrait to a model at 1024, many triangles kept (it is a target, not a game mesh). Optional three-quarter and profile pictures of the same person improve it. |
| H2 | Landmarks | `head.landmarks` | render the target from the front and both three-quarter views; find the face landmarks in each picture (478 points); cast them back onto the surface to get 3D landmarks. The template's are stored once. |
| H3 | Align | `head.fit` (part 1) | rigid fit and one scale from the landmarks. |
| H4 | Wrap | `head.fit` (part 2) | landmark-driven warp, then non-rigid fitting of the template to the target with a smoothness term, coarse to fine. Masks: eyelid rims, inner lips, mouth interior and ears keep the template's own shape; where hair covers the skull the template's skull is kept (the hair mask comes from the target's colour and from H2). |
| H5 | Detail | `head.bake` | face-region surface detail from the target as a normal map on the template's UVs. Colour: the portrait itself, with its own lighting taken out first (`mesh.delight`; it is one picture, so there are no views to disagree), projected onto the template (the sharpest source there is), filled from the target's texture where the portrait cannot see, then matched in tone to the body's neck. |
| H5b | Skin detail | `head.skin_detail` | pore-scale relief and roughness that no bake at this size can hold, made by rule and laid under the baked detail: fine noise for pores, a cell pattern for fine lines, slow unevenness over the whole face; roughness from curvature, occlusion and colour. Masked to skin (not lips, lids or brows); strength by tier, off for the gameplay head. |
| H6 | Eyes | `head.eyes` | the template's eyeballs set into the sockets; lids closed onto them (no gap, no poke-through); iris colour sampled from the portrait or given; an eye bone each. |
| H7 | Mouth | `head.mouth` | teeth, gums, tongue and the mouth's inside placed from the jaw landmarks. |
| H8 | Shapes | `head.shapes` | the template's expression shapes carried onto the wrapped head (same topology: each shape's movement re-applied in the wrapped head's local frames), also onto lower teeth and tongue. Each shape is checked: a blink closes, the jaw opens the lips, no eyeball shows through a lid, teeth do not cross lips. |
| H9 | Levels | `head.lod` | the close-up head and a gameplay head with a short list of shapes. |
| H10 | Gate | `gate.run` | section 9's head set. |

**Which template.** Run both through H2 to H10 on the same portrait and let the gate decide:

- **MakeHuman head** (assets CC0; the Blender add-on is installed in the owner's Blender, not in Polysmith's, and is not
  needed: its base mesh is read as a file, fetched pinned from the add-on's repository). Needs the asset packs for
  system assets, the 52 ARKit face units and the viseme sets installed first. *(Corrected in Phase 2: the face-unit pack
  holds 52, one per ARKit name, each a vertex-offset target on MakeHuman's base mesh. The base mesh itself is not in the
  system assets but in the MPFB add-on's own data; the eyes, teeth and tongue are proxies fitted to it by their
  `.mhclo` files.)*
- **ICT-FaceKit light** (MIT): 53 expression shapes with ARKit names, eyes with lashes, 32 separate teeth,
  gums, tongue, 100 identity shapes from scans.

GNM Head (Apache-2.0) has the richest anatomy but its expressions are not ARKit-named and it has no Blender
route; it waits for section 13. FLAME is allowed only as "FLAME 2023 Open".

**Shape names** are the 52 ARKit names plus 15 visemes, on every character, so one face animation plays on
anyone.

**The head is its own mesh.** The engine stores every shape for every vertex of a mesh, so shapes live on
the head mesh only, never on the body.

**Done when:** from one picked portrait, with no hand edit, the gate's close-up stills show eyes, brows and
lips that read at 1080p; the blink, jaw-open, smile and one viseme stills are clean; the landmark error
against the portrait is under the mark set in the first run; and the whole thing ran from the connector.

### 5.2 Hair

Section 6.

### 5.3 Hands

Generated hands are the weakest part of a generated body: fused fingers, no knuckle loops. Treat them as the
head is treated.

| # | Stage | Operation | What it does |
|---|---|---|---|
| N1 | Find wrists | `hands.find` | from the body's skeleton when it has one, else from the silhouette and a hand-landmark pass on a render. |
| N2 | Graft | `hands.graft` | cut the body at each wrist; set a template hand (clean quads, finger bones, tested weights) in its place, scaled to the forearm, posed to the body's arm; bridge the wrist loop. |
| N3 | Skin | `hands.skin` | skin tone and detail carried from the body's forearm; a glove or gauntlet stays generated when the entry says so (`"hands": "as made"`). |
| N4 | Finger poses | `hands.poses` | a library by rule: relaxed, fist, point, grip (three widths), flat, spread. Each is a set of curl and spread angles per finger, so any motion can be given hands. |
| N5 | Gate | `gate.run` | fist, point, grip and spread stills of each hand. |

Template hands: MakeHuman's (CC0) first. The hands on Meta's Momentum Human Rig and on Anny (both
Apache-2.0) are the alternatives.

**Done when:** a generated body with fused fingers comes out with hands that make a clean fist and a clean
point at the gate, and a walk cycle with relaxed hands shows no pinching.

### 5.4 The body, the skeleton and the motions

| # | Stage | Operation | What it does |
|---|---|---|---|
| B1 | Body | `generate.model`, `mesh.tidy` | as now: an A-pose picture to a clothed figure, real height, facing front. For a person with a separate head, the body picture has short or tied-up hair and a plain neck. |
| B2 | Join | `head.join`, `hands.graft` | head at the collar (found from the skeleton), neck reaching into the collar, tone matched. *(Corrected in Phase 2: a generated body wears its own hair, hanging over its neck and shoulders, and a flat cut at the collar leaves a box of hair stumps round the new neck. The body's hair is found and left out, the body is cut just above its shoulder joints, and a yoke shaped like a trapezius, in the body's own clothes, closes the shoulders round the head's neck.)* |
| B3 | Atlas | `body.atlas` | one sheet before the rigger, with the head and the hands given far more room than their size. |
| B4 | Rig | `body.rig` | the rigger gives a skeleton and weights; our own mesh is kept and the weights are carried onto it by match and fill (`body.weights_transfer`): copied only where the two surfaces lie close and face the same way, then solved smoothly across everything in between. Loose clothing, hair shells and accessories take their weights from the body the same way. |
| B5 | Weights | `body.weights` | template parts keep their own tested weights; the seam is blended; the rest is smoothed so that joints do not collapse (the pose-interpolation idea from the PIS paper, written here: no training needed). |
| B5b | Correctives | `body.correctives` | plain skinning pinches elbows and knees and wrings forearms. Twist bones in the forearms and thighs take a share of the twist. Helper bones at elbows, knees and shoulders are built from examples: the body is posed in Blender under a better deformer, and extra bones with their weights are fitted to reproduce those shapes, each driven by the bend and twist of the joint it serves. Principal tier only. |
| B6 | Extra bones | `body.bones` | an eye bone each, hair chains, cloth chains where an entry asks; nothing is added to the humanoid set. |
| B6b | Baked cloth | `body.bake_sim` | for a motion that matters (a dance, a walk in a long skirt): the garment region is simulated as cloth in Blender over that motion, and the moving shape is turned into a handful of extra bones, weights and an animation track by skinning decomposition (Dem Bones, BSD 3-Clause). It plays as an ordinary animation. Motions with no bake keep their sway chains. |
| B7 | Motions | `body.motions` | the motion library fitted to the body; finger poses layered in; each motion's ground speed measured. |
| B8 | Levels | `body.lod` | explicit levels by tier. |
| B9 | Gate | `gate.run` | section 9's body set. |

**One bone layout for every humanoid.** The same bone names and hierarchy on everyone, each with their own
proportions, so every animation plays on everyone. A character's own way of moving comes from their own set
of motions (walk, idle, gestures), not from a different skeleton. The layout is the Mixamo-named one the
forge already produces, mapped once to the engine's humanoid profile.

**Riggers.** Make-It-Animatable stays as it is. UniRig and its successor SkinTokens (both MIT) and Puppeteer
(Apache-2.0) are run beside it on three bodies and judged at the gate; a rigger is only a source of a
skeleton and first weights, so swapping one changes nothing downstream. RigAnything is not used (its licence
is research-only).

**Done when:** one principal character goes from pictures to a gate pass at both levels, with the head, the
hair and the hands from their lanes, and plays the whole motion library in the gate with no hand edit.

---

## 6. The hair lab

There is no commercial-clean model that turns a picture into game hair: the trained ones found are
research-only, and so are the hair datasets they were trained on. What can be used is (a) the hair shape and
colour the image-to-3D model already gives, (b) a method published in 2026 that recovers strand flow from
exactly that kind of mesh with **no training at all**, (c) the published recipes for turning strands into
cards, (d) Blender's own hair curves, and (e) libraries of ready hair with usable licences. So Polysmith
builds its own.

### 6.1 Three levels of hair

| Level | What it is | For |
|---|---|---|
| Shell | the generated hair surface, smoothed, own material with sheen along the flow | gameplay distance |
| Shell + cards | a thin shell under strips of textured hair that break the silhouette, the fringe and the ends | close-ups, film |
| Library | a ready hairstyle fitted to the head | when the shell cannot be read (tight curls, very fine hair) |

Solid structures (a braid, a bun, a tight ponytail) stay as shell geometry with a normal map at every level;
only the loose hair around them becomes cards.

### 6.2 Stages

| # | Stage | Operation | What it does |
|---|---|---|---|
| R1 | Split | `hair.split` | hair = the likeness target minus the wrapped template head (which is also the scalp). Keep the largest connected piece; close it. |
| R2 | Shell | `hair.shell` | smooth, re-mesh to a triangle budget, keep the colour, make a flow map for the sheen. This is the gameplay level and is always made. |
| R3 | Flow pictures | `hair.flow` | render the hair from six views (front, left, back, right, two from above). Find the direction hair runs in each picture with a structure tensor. Two sources are tried and scored: the shell's own colour and shading, and a "strands made clear" version of each render painted by the picture model already on the machine (an Apache-2.0 editing model). |
| R4 | Marks | `hair.mark` | the assistant looks at the six renders and gives, as points on a named view: the parting line, and the outline of anything tied (ponytail, bun, braid). In the window a person can draw the same marks. No marks: loose hair parted nowhere. |
| R5 | Field | `hair.field` | lift each picture's directions onto the surface and average them per vertex without sign. Fill the unseen parts smoothly. Give the directions a sign by rule: hair leaves the scalp, loose hair runs with gravity, gathered hair runs toward its tie, tied hair runs away from it. Fill the volume between scalp and surface on a graph of about ten thousand points, cut along the parting. |
| R6 | Strands | `hair.strands` | seed on the scalp and follow the field to the hair's edge; fill gaps by seeding wherever no strand passes. Thousands of guide strands, not tens of thousands: cards need fewer. Saved as Blender hair curves. |
| R7 | Cards | `hair.cards` | cluster strands by shape; lay one strip along each cluster's middle strand, as wide as the cluster, turned to face out; add crossed strips where the hair is thick, and a cap on the scalp for the hairline. Draw each cluster's strands into its strip's texture (colour, cut-out, depth as a normal map, flow, root-to-tip); cluster the textures a second time so strips share them; pack one atlas. |
| R8 | Sway | `hair.bones` | a few bone chains down the hair (long hair about eight; a ponytail or braid one each), strips and shell weighted to them, with head, neck and shoulder colliders written for the engine's spring bones. |
| R9 | Library | `hair.fallback` | fit a ready hairstyle to the scalp (scale, wrap to the skull, recolour). |
| R10 | Gate | `gate.run` | head turn stills, a wind still, the back, and the hairline in close-up. |

R3 to R6 follow "Strand-based Hairstyle Generation via Large Reconstruction and Multimodal Models"
(arXiv 2608.13679), which uses an image-to-3D mesh, a multimodal model for guidance pictures and marks, and
classical geometry, with no hair-specific training. Here the mesh comes from TRELLIS.2, the guidance
pictures from the local picture model, and the marks from the assistant through the connector. Its code is
not published; it is written here from the paper. Its stated limits apply: tight curls and braids fail,
which is why 6.1 keeps braids as shell and sends tight curls to the library.

R7 follows the published card recipes (cluster, fit strips, bake, share textures, add a cap and crossed
strips). The code released for one of them has no licence stated, so none of it is copied.

*(Corrected in Phase 3.)* R1: "close it" means the piece's open edge at the head is tucked just under the scalp; edges
far from the head (hair running into a bust's shoulders) stay open, since a closed mesh is not needed for the volume (it
lies between the scalp and the surface). R3: the target's own colour alone gives usable directions (coherence 0.5 to 0.65
on the first subject), so the picture-model source is optional (`source: both`, six jobs on the card) and scored against
it. R5: the shell is written again with the field's directions, as tangents. R10: scalp showing, strips seen edge-on and
overdraw are measured by Polysmith's own renderer on the same file before the engine draws (the engine cannot count
layers); the hairline's own 5 mm band is left out of "scalp showing". 6.3: MakeHuman's hair is in the system assets
Phase 0 already fetches. The patent look on the older pieces found two patents on single-view image hair modelling
(ledger, `polysmith_hair_field`); recorded, not judged.

### 6.3 What is borrowed, what is written

| Piece | Source |
|---|---|
| Hair curves, interpolation, clump and curl nodes | Blender (built in) |
| Strand flow from a generated mesh | **written here** from arXiv 2608.13679 |
| Strands to cards and atlas | **written here** from the card papers; the GPL card add-ons may be read as reference |
| Sway | the engine's own spring-bone node; chains and colliders written by Polysmith |
| Sheen, cut-out edges | the engine's standard material (anisotropy, alpha hash) |
| Ready hair | MakeHuman hair (CC0) and the hair already on the machine's library shelf with CC-BY 4.0 or Fab Standard licences |
| Brows and lashes | from the template head; colour from the portrait |

**Done when:** a long, mostly straight hairstyle goes from a likeness target to shell + cards + sway with
one set of marks and no hand edit, and passes the gate's hair set; a braid stays solid and sways; a curly
style is sent to the library by rule and comes back fitted.

---

## 7. Face and body performance (later)

Polysmith makes the instrument; these make it play. They are here so that the head is built ready for them.

| Piece | Route | State |
|---|---|---|
| Speech to mouth | the audio-to-mouth-shape tool the forge already fetches (its licence is an `unread` ledger entry until Phase 0 reads it), mapped onto the 15 visemes | ready when the head is |
| Singing to mouth | word timings from the song's own lyric alignment, words to phonemes, phonemes to visemes with held vowels given their note's length (vowels carry singing; consonants are short) | to write; no model needed |
| Speech to whole face | NVIDIA Audio2Face-3D (SDK MIT, weights under NVIDIA's Open Model License, marked commercial) | optional |
| Face from a camera | MediaPipe face tracking (Apache-2.0) gives the same 52 names per frame; smooth; write an animation. Shoot 1080p or 4K at 60 frames a second, flat front light, start each take neutral. | to write |
| Fingers from a camera | MediaPipe hand tracking, 21 points a hand, to finger curls | to write |
| Body from a camera | one still camera, the whole body in frame. A body is found in every frame (SAM 3D Body into MHR, both in the ledger); then our own pass: smoothing over a sliding window in the body model's own numbers, a floor found from the frames where a foot is planted, feet locked while planted, and the motion fitted to the shared bone layout like any library | to write; the per-frame model is an optional ComfyUI ability |
| Gestures while speaking | every model found gives motion in a body format this plan cannot use | not used; gesture sets come from the motion library and the camera |
| Wrinkles | stills of held expressions from a high-resolution camera become detail maps that fade in with the matching shape | later |
| New motions from words | Kimodo (code Apache-2.0, weights under NVIDIA's Open Model License), fitted to our skeleton like any library | optional |

Not used: HY-Motion (its licence forbids using its output in the EU, the UK and South Korea).

---

## 8. The connector (MCP)

Few tools, many operations, the pattern RPG_Forge's connector already uses.

| Tool | What it does |
|---|---|
| `polysmith_status` | queue, card, ComfyUI, Blender, gate, disk, what waits for a look. Answers in a second or two. |
| `polysmith_search` | finds the operation for a wish, with its exact input. |
| `polysmith_call` | runs one operation: `op`, `input`, `who`, `dry_run`, `idempotency_key`. Long work returns a job id at once. |
| `polysmith_job` / `polysmith_wait` | one job; wait up to 50 s then show it. |
| `polysmith_look` | **the important one.** A render of an asset: `view` (front, side, back, three-quarter, top, face, left hand, right hand, hairline, or a camera), `shading` (textured, clay, wire over clay, weights for a bone, UV, normals, flow), `pose` (rest, or a named pose or shape), `stage` (any checkpoint). Returns the picture. |
| `polysmith_pictures` | any picture in the work folder by path, downsized. |

Operations (called through `polysmith_call`):

```
comfy.find  comfy.connect  comfy.check  comfy.models  comfy.workflow_add  comfy.test
asset.new  asset.get  asset.list  asset.checkpoint  asset.rollback  asset.export  asset.note
generate.model
mark.views  mark.add  mark.lift  mark.parts  mark.list  mark.clear
mesh.tidy  mesh.mend  mesh.measure  mesh.retopo  mesh.uv  mesh.bake  mesh.texture_up  mesh.lod
mesh.collision  mesh.split_part  mesh.articulate  mesh.delight  mesh.repaint
head.landmarks  head.fit  head.bake  head.skin_detail  head.eyes  head.mouth  head.shapes  head.lod  head.join
hair.split  hair.shell  hair.flow  hair.mark  hair.field  hair.strands  hair.cards  hair.bones  hair.fallback
hands.find  hands.graft  hands.skin  hands.poses
body.atlas  body.rig  body.weights_transfer  body.weights  body.correctives  body.bones  body.bake_sim
body.motions  body.lod
gate.run  gate.result
licence.list  licence.check  licence.add
recipe.run        a named chain of the above, e.g. person_principal, prop_hero, head_only
script.run        one Blender script, kept with the asset, marked in its record
forge.handoff     hand a finished asset to RPG_Forge for review
```

Rules the connector keeps:

- Every changing operation checkpoints first. `asset.rollback` puts any stage back.
- Every answer gives sizes in metres, the up axis and the front, so nothing is ever a hundred metres tall.
- A job that needs the card says who holds it and waits; it never starts a second ComfyUI job.
- `script.run` is the only way to run free code. It runs in Blender on a copy, and its script is saved in
  the asset's record.
- `dry_run` says what would happen and changes nothing.
- An operation that would use a tool not marked commercial-OK refuses unless the asset is marked
  `test only`, and such an asset cannot be exported or handed on.

Recipes are how an assistant makes a whole character in a few calls: `recipe.run person_principal` with a
portrait, a body picture and a tier runs sections 5 and 6 in order, stops at each gate, and shows the
stills.

---

## 9. The gate, and what a game receives

### 9.1 The gate

A run of the game engine, with no one at it, on a small project in `gate\` (a small window shows while it draws; the
engine's headless mode cannot render). Input: a model and a test set. Output:
stills, and a result file with measurements. Light presets are named (a neutral studio, plus any a game
adds as a file) so that a model is judged under the light it will be seen in.

| Set | Stills | Measured |
|---|---|---|
| Thing | turntable of 8, beside a 1.8 m figure, each level of detail, collision overlay | size, triangles per level, draw calls, texture memory |
| Head | front, both three-quarters, profile, close-up of eyes and mouth; blink, jaw open, smile, brows up, three visemes, eyes left and right | landmark error against the portrait (as a share of the distance between the eyes), lid gap in a blink, shapes present by name |
| Hands | fist, point, grip, spread, each hand | fingers crossing each other, volume lost at knuckles |
| Body | A-pose, deep squat, arms up, twist, sit; six frames of walk and run | volume lost at elbow, knee, shoulder; feet sliding; parts crossing |
| Hair | head turned left and right, from behind, wind, hairline close-up | scalp showing, strips seen edge-on, triangles, overdraw |

The assistant sees the stills through `polysmith_look` and `gate.result`. A fail names the stage to go back
to. A pass writes the result into the asset's record; only a passed asset can be exported for a tier.

**Keeping the look honest.** A look is only worth something if it is the same look every time.

- **One fixed set of cameras, lights and sizes per test set**, saved with the result, so two runs can be
  laid side by side.
- **Measurements come first.** A look never overrules a failed measurement; it can fail what the numbers
  passed.
- **A defect has a name.** The one looking answers from a fixed list (hole, floating piece, melted detail,
  painted-in light, visible seam, stretched texture, wrong size, parts crossing, flat face, dead eyes,
  scalp showing) and marks where, so a fail says what and where, not just "worse".
- **Is the new one better?** When two versions are compared, the question is put twice with the order
  swapped, and counts only if both answers agree.
- **One still under a moving light** in every set, because painted-in light only shows when the light moves.

### 9.2 The delivery contract

- **Format:** glTF 2.0 binary (.glb), textures inside, metres, Y up, the model facing the engine's forward.
- **People:** one skeleton node; meshes `Body`, `Head`, `Eye_L`, `Eye_R`, `Teeth`, `Tongue`, `Hair`,
  `HairCards`; bones in the shared layout plus `Eye_L`, `Eye_R` and named hair chains.
- **Shapes:** on `Head` (and the matching ones on `Teeth` and `Tongue`), named with the 52 ARKit names and
  `viseme_*`.
- **Levels of detail:** shipped as explicit meshes. The import preset turns the engine's automatic
  generation off for skinned meshes.
- **Materials:** skin with subsurface scattering in skin mode; eyes with a refracting cornea; hair with
  anisotropy and hashed cut-out; teeth plain. Two MIT shader sets for the engine exist for skin and eyes
  (see the ledger) and are the starting point.
- **Sway:** a small resource listing each hair and cloth chain with stiffness, drag and gravity, and the
  colliders, for the engine's spring-bone node.
- **Correctives:** a small resource listing each twist and helper bone, the joint it watches, and the rule
  from that joint's bend and twist to the helper's place, turn and size, with the short engine-side script
  that applies it. Baked cloth arrives as extra bones and ordinary animation tracks.
- **Things:** the mesh, its levels, its collision shapes as named child nodes, pivots at the hinge for
  parts that move, named sockets.
- **Beside every model:** `.prov.json` (how it was made and under which licences) and the import preset.
- **The skin's extra pictures (build F, E4):** inside the .glb, named in the file's and the `Skin` material's
  extras `polysmith_skin` by their index in `textures`: `pores_tile` and `pores_mask` (strength and scale by region;
  `pores.tile_mm` and `pores.sheet_mm` give the tiling), `wrinkles_a` and `wrinkles_b` (six sets, one per channel,
  each turned up by the weights of the shapes `wrinkle_sets` lists), `states_a` and `states_b` (flush, pallor, sweat,
  tears; grime, bruise, sun), `makeup` and `bare`, `thin_measured`, `roughness_rule`, `pigment`. Which are packed
  depends on the tier.
- **The kit (build F, block E):** `polysmith\export_kits\godot\`: `polysmith_person.gd` sets a person up from the
  .glb alone (shaders, sway, correctives, living eyes, wrinkles by shape weight); `polysmith_player.gd` plays
  `perform.json` with its sound; the skin, iris, cornea and hair shaders; a plain-material preset. The full list,
  every key and every file beside the model: `docs\KIT.md`.

---

## 10. The window

A local web page served by the service and opened by `polysmith.bat` (the forge's window works the same
way, and it leaves a Mac version open). The 3D view is three.js (MIT): orbit, clay and wire, a slider for
every shape, a bone list that shows weights, a level-of-detail switch.

Each area has its own section in the sidebar and nothing is mixed:

| Section | What is there |
|---|---|
| Home | the card, the queue, what is running, what waits for a look |
| Connect | every ComfyUI found or added, what each can do (ready, nearly, not here), the exact fix for each gap, a button that makes one small test model; Blender and the game engine are checked on the same page |
| Assets | every asset as a card with its tier, its stage and its last gate result |
| People | one person: Head, Hair, Hands, Body, Motions as tabs, each with its stages, its 3D view and its stills |
| Things | one thing: stages, levels of detail, collision |
| Hair lab | the six renders with the marks drawn on them (a person can draw or move a mark), the flow, the strands, the cards |
| Gate | walls of stills by set, pass and fail, before and after |
| Runs | every run: what ran, how long, its log |
| Licences | every tool, its licence as read, where and when, and which assets it touched |
| Notes | notes between the person and the assistant about an asset (plain list by asset; not an inbox) |
| Settings | folders, the ComfyUI addresses, the Blender and engine paths, the card lock, tiers and budgets |

How it looks matters: results are shown large, and every part of a model is coloured by how it was made
(generated, template, library, baked, hand-edited, script) in the 3D view and on the cards.

---

## 11. The licence ledger

`polysmith\licences.json`, one entry a tool, model, template or library:

```
key · name · role · licence · read_at (URL or file) · read_on (date) · commercial_ok (true/false/unread)
· conditions (credit line, licence text must travel, where it may not be used) · note
· patent_look (for a method written here: date, what was searched, what was found; else empty)
```

- `unread` is the state of anything whose licence nobody has opened yet. It blocks export exactly as
  `false` does. Phase 0 reads them.
- A copy of every licence text is kept in `docs\licences\` when the source allows it, because a file on the
  disk is the only copy that cannot change. Licence *pages* (a web page or a model-card PDF that states a licence) are
  saved by `fetch.bat` into `docs\licences\fetched\` on the computer that runs it and are not pushed: they are other
  people's pages. *(Phase 0)*
- A credit line that a licence asks for (CC-BY, a library's request) is written into the asset's record and
  collected by `licence.credits` for a game's credits.
- If a source later changes its licence, the entry is updated with the date and affected assets are listed.
- A workflow a person brings is an entry too. It starts `unread`; its owner lists the models and node packs
  in it, and Polysmith fills in the ones it already knows.
- **A method written here from a published idea is an entry too.** A licence covers someone's code, not
  their method, so a method may be written from its paper. Two rules keep that clean. It is written from
  the paper, never with the authors' code open, when that code has no licence or a research-only one. And
  because a patent follows the idea and not the code, a method that came out of a company's lab is not
  built until a patent look is recorded in its entry. The look is a record of a search, not legal advice.
- **Algorithm or trained model.** An idea that is an algorithm can be written here. An idea whose worth is
  in trained weights can only be had by training on data this project may use; that is a research track,
  not a build.

The first entries, with what was read and where, are in `RESEARCH_LEDGER.md`.

---

## 12. The phases

Each phase becomes one or more numbered builds. A build is small enough to finish in a session, ends with a
quick test on real assets, and leaves everything it did in the log.

### Phase 0 · Ground

- The repository's skeleton, the install .bat, the doctor .bat, the log, the settings file, the small Python
  environment. Licence of the repository chosen (see section 14).
- The ledger, filled from `RESEARCH_LEDGER.md` (section 8a included); every `unread` entry read at its
  source; the `patent_look` field present on every entry.
- Templates fetched with their licence files: MakeHuman system assets, face units and visemes; ICT-FaceKit
  light.
- The ComfyUI connection layer: connections, finding, abilities, the shipped generation workflow with its
  field map, `comfy.check`, `comfy.models`, polite queueing, and the optional lock file proven against a
  running forge.

**Done when:** `doctor.bat` finds Blender and the engine, finds every ComfyUI on the default addresses and
says what each can do; with the model files moved away it names each missing file and its folder; with no
ComfyUI running it says which stages are off and nothing fails; the ledger lists every tool in this plan
with no `unread` left among those Phase 1 to 3 use; the lock test passes with the forge's queue running.

**Done note, Phase 0 (2026-12-10).** Gone as far as this build's shell allows; the rest is three .bat runs on the
owner's computer.

*Built.* The repository's skeleton: `LICENSE` (GPL-3.0-or-later), `.gitignore`, `polysmith\`, `workflows\`, `templates\`,
`tests\`, `tools\`, `docs\COMFYUI.md`. `install.bat` (Polysmith's own environment in `local\venv`; core packages must
install, optional ones are tried one by one; a check that no PyTorch came in; every cache and temporary file under
`local\`). `doctor.bat`, `fetch.bat`, `lock_test.bat`, and `push.bat` on the forge's pattern (message from
`COMMIT_MESSAGE.txt`, refused if it carries an attribution line or a word from `local\commit_words.txt`; a size guard;
the message file is moved to `local\commit_messages\`, not deleted). One log a day and one folder a run under `logs\`.
`local\settings.json`. The ledger `polysmith\licences.json` (91 entries at first; see below) with 49 licence texts in `docs\licences\`.
The ComfyUI layer: connections (address, key header, route prefix, folder, managed elsewhere, lock file, the card's
other ComfyUIs), finding on the default and listed addresses, six abilities marked ready / nearly / not here with the
exact fix, routing to the first ready connection, the stages switched off without one, the shipped TRELLIS.2 / Pixal3D
workflow with a field map per ability and a check that it fits a running ComfyUI's node list (nothing is sent),
`comfy check`, `comfy models`, polite queueing, out-of-memory named and never retried, and the card lock copied from the
forge with its protocol unchanged. ICT-FaceKit light fetched (169 files at a pinned commit, every hash checked) beside
its licence.

*Tested here,* on the real template, field maps and ledger: 19 quick tests pass. `doctor` with no ComfyUI, Blender or
engine reachable named each with its fix, listed the four stages switched off, and nothing failed. The lock test passed
against a lock file of its own.

*Not tested here, and why.* This build's shell is not the owner's computer: it cannot reach the ComfyUIs, Blender, the
engine or the forge's lock file, and its network does not allow the MakeHuman hosts or Hugging Face. So `doctor.bat`,
`fetch.bat` and `lock_test.bat` do those checks on the owner's computer, each keeping its report in `logs\runs\`.
"With the model files moved away" is shown by `doctor.bat --pretend-missing <files>` (the real model lists, those files
treated as absent) instead of moving another program's files; a running rigging ComfyUI, which has none of the
generation files, gives the same report for real.

*Fixed on the way.* The plan's ability table and the research ledger's file table lacked two files the shipped workflow
loads (the DINOv3+NAF encoder, both models; MoGe-2, Pixal3D), so DINOv3's conditions apply to TRELLIS.2 models too. The
forge's request helper clears ComfyUI's whole queue and interrupts whatever runs when a request times out; Polysmith's
copy stops and removes only its own request (the forge itself is not changed).

*Ledger.* Every unread row was read at its source except two, neither used before Phase 6 or the research tracks: the
QuadLoom paper (the fetch service's limit, twice) and the forced aligner's pretrained models. What changed is in section
11 of the ledger.

*The plan's change of 2026-12-10 16:45 (section 16, second pass) was picked up,* for Phase 0 only. The ledger now has
114 entries, each with a `patent_look` field, and includes section 8a of the research ledger; its unread rows were read
at their sources and 10 more licence texts saved (59 in `docs\licences\`). The two rows marked "needed" have a patent
look recorded as a search only (a general web search engine; no patent database was queried directly; no patent
turned up; no judgement made). UltraTex's weights stay unread: their page states no licence (Phase 5). The three new
optional abilities (`picture.delight`, `picture.segment`, `texture.repaint`) are declared with no shipped workflow;
doctor lists them as "optional, no workflow yet", never as a fault, and never routes to them. Nothing else from the
additions was built. On the way, doctor no longer stops when a program path in the settings cannot be read from where
it runs. 20 quick tests pass.

*On the owner's computer, 2026-12-10 17:15.* `fetch.bat`: MakeHuman system assets, face units and both viseme packs
fetched and unpacked (no licence file inside any of the zips), with their pages; 12 of 13 licence pages saved (the one
that needs a Hugging Face sign-in was replaced by the Marigold repository's own copy). `doctor.bat`: Blender 5.3.0 and
Godot 4.7.2 found; both templates fetched; ledger clean for Phases 1 to 3; "All checks passed". Neither ComfyUI was
running, so the ability report against a real ComfyUI, the missing-file report and the lock test with the forge's
queue running are still to do. `doctor.bat --pretend-missing` with no file list stopped with an error; fixed (no list
now means every generation model file).

*17:27 and 17:34, with the art ComfyUI up (0.44.0, 16 GB card).* Both generation abilities READY at the proven 1024
preset; picture.edit and texture.upscale ready; the rigging abilities "not here" (the rigging ComfyUI was not running);
`body.rig` the only stage switched off. With every generation file treated as absent, each was named with its folder
and source, and `generate.model` was switched off. Fault found: the shipped-workflow fit check stopped on the seed field
(which names a node type, not a node) and reported "DOES NOT FIT"; fixed, with a test that builds the request for both
models on the real template. doctor now also keeps each ComfyUI's node list and model lists in its run folder. The fit
against the real node list and the lock test are still to run.

*17:42.* doctor: the shipped workflow fits the art ComfyUI's own node list (1,318 node types) for both models; checked
again here from the node list doctor kept, at 1024 and at 512, with no problem found. "All checks passed." Lock test:
every step passed against the forge's real lock file (taken, read as the forge reads it, beaten, given back as the forge
gives it back). The forge's world queue was not running, so the lock it found was the dead one from 16:32, which the test
took over by the shared rule; the forge was not seen taking the card back. That last part, the lock test with the
forge's queue running, is the one item of Phase 0's "Done when" still open.

*Closed, 17:45, by the owner's decision:* that item is deferred, not dropped. The forge's world queue will not run
again until it uses Polysmith, so the live test runs then: `lock_test.bat` while the forge's queue holds the card.
Everything else in Phase 0's "Done when" is met. Phase 1 is next.

### Phase 1 · Core, connector, look, gate

- Project store, asset record, checkpoints and rollback, the job queue, runs in their own folders.
- Blender runs; `mesh.tidy`, `mesh.measure`; `polysmith_look` in every shading.
- The connector with its seven tools and the first operations; `mcp_setup.bat`, and the extension-file route
  for an app that will not start a settings-file connector.
- The gate project and the Thing set, with its fixed cameras and lights and the named defect list.
- Marks: `mark.views`, `mark.add`, `mark.lift`, `mark.list`, `mark.clear`, drawn over `polysmith_look`.
- The window's shell: Home, Assets, the 3D view, Runs.

**Done when:** from the connector alone, a model already on the disk is taken in, tidied, measured, looked
at in clay and wire, sent through the gate, and rolled back a stage; and a line marked on one render lands
on the right triangles when looked at from another side.

**Done note, Phase 1 (2026-12-10).** Built in full; tested here as far as this build's shell reaches. Blender, the game
engine and the connector itself are tested by one .bat on the owner's computer (`phase1_test.bat`), which runs this
phase's "Done when" from the connector alone. Until that has run and passed, "Done when" is not yet shown.

*Built.*
- *Core.* `polysmith\store.py`: an asset's folder and record (section 2's record: sources with hashes, every stage's
  operation, parameters, tool keys, input and output hashes, who and when, checkpoints, marks, gate, licence lines,
  notes); checkpoints before every change; rollback by steps or to a named stage, with the stages undone moved under
  `_moved\`, never deleted; `test only` assets; `exportable` (never test-only, never a tool that is not commercial-OK,
  only after the gate). `polysmith\jobs.py`: the job queue as files (pending, running, done, failed) and one worker,
  started by any face that queues a job, stopping after three quiet minutes. Every operation is a run in `logs\runs\`.
- *Geometry,* copied from the forge: the .glb reader, the rasterizer and the level, loose-piece and glass checks
  (`polysmith\geom\`). New: `cameras.py`, one camera definition read the same way by Blender, the numpy rasterizer
  (which triangle each pixel shows) and the gate; `measure.py` (`mesh.measure`: size against the record's real size,
  floor, pieces, open and non-manifold edges, level, loose pieces, white mirrors, thin walls seen through along six
  axes, texel density, texture memory, unsure metal, the tier's starting triangle budget).
- *Blender runs* (`polysmith\blender.py`, the forge's turns): `--background --factory-startup`, user folders under
  `local\home\blender`, one folder a run. Scripts in `blender\`: `tidy_model.py` (the forge's, plus a turn to face +Z),
  `to_glb.py` (.fbx, .obj, .blend in), `look.py` (Workbench: textured, clay, wire over clay, normals, weights),
  `gate_figure.py` (the gate's 1.8 m figure from the MakeHuman system assets).
- *Looks:* `polysmith_look` in textured, clay, wire, normals, weights (needs a skeleton) and uv (drawn without
  Blender); flow says it comes with the hair lab; poses other than rest say they come with the skeleton; the face, hand
  and hairline views say they need landmarks.
- *Marks:* `mark.views` (seven views at 768, each with its camera, and the outline agreement between Blender's picture
  and Polysmith's triangle map), `mark.add` (point, line, region, box), `mark.lift` (each marked pixel names its triangle;
  regions voted across views, unseen triangles filled from neighbours, disagreement counted), `mark.list`,
  `mark.clear`; lifted marks are drawn over every later look of the same model. Ledger entry `polysmith_mark_lift`,
  with its patent look recorded.
- *The gate:* `gate\` (a Godot project nothing is imported into; `gate_run.gd` reads the model at run time), the Thing
  set (turntable of 8, the 1.8 m figure, one still under a moving light) with fixed cameras, the neutral studio light
  preset (a game's own in `local\gate_lights\`), the engine's own measurements judged first, `gate.result` with the named
  defect list, "where" for every defect, the stage to go back to, and the two-orders comparison. `docs\GATE.md`.
- *The connector:* `polysmith\connector\` with the seven tools, run in its own `local\venv_mcp`, every operation in
  Polysmith's own environment one process a call (the forge's pattern); `mcp_setup.bat` (changes the app's settings file
  only on Y, keeping a copy first), `mcp_extension.bat` (the extension file, for an app that will not start a
  settings-file connector). Operations beyond section 8's list, kept small: `look` (behind `polysmith_look`),
  `gate.sets`, `jobs.list`, `jobs.get`. `docs\CONNECTOR.md`.
- *The window's shell:* `polysmith.bat`; Home, Assets (each asset with its three.js 3D view in textured, clay, wire and
  normals, its stages, Blender looks, marks, gate, licences and buttons for the Phase 1 operations), Runs. three.js
  0.187.0 is kept in the repository (MIT, its licence beside it), so the page needs no network.

*Tested here,* with no Blender, engine or connector library in this shell: 14 quick tests (`tests\test_phase1.py`) on
the real raw image-to-3D model named in `local\test_model.json` (15,000 triangles), and Phase 0's 21 still pass. Taken
in; measured (1.0 m tall where 0.65 m was asked and standing 0.5 m below the floor, both rightly failed until tidied;
one piece; no open or non-manifold edges; level; texture 496 pixels a metre); a line drawn down one leg on the front
view (rows 391 to 686, column 168) landed on 83 triangles whose centres span world height -0.45 to 0.01 m at x -0.32
to -0.29 m, where the line's pixels map to -0.43 to -0.01 m at x -0.31 m, all on the front of the model; every
triangle's centre lay on the line within its own size; seen from the right, the mark covers 2,671 pixels. Rollback
moved the stage it undid; a cleared mark was moved; a dry run changed nothing; a retried call with the same key was not
done twice; the worker ran a queued job and kept its answer; the window served its page, three.js and the status.

*Not tested here, and why.* This shell is not the owner's computer: it cannot run Blender, the game engine or the
Claude desktop app. `phase1_test.bat` does it all through the connector (the MCP library's own client talking to the
connector as the app does): take in, tidy, measure, look in clay and wire, the gate, the marks with the outline check
(Blender's picture against Polysmith's own, 0.97 or better), rollback; every answer and picture it got is kept in its
run folder. `polysmith.bat` shows the window.

*Fixed on the way.* The plan said the gate runs headless; the engine cannot draw headless (section 2 and 9.1
corrected). The job worker was started from the data folder instead of the code folder. A failed conversion in
`asset.new` now moves its half-made stage aside, as `mesh.tidy` does. The ledger: `polysmith_mark_lift` added; three.js's
vendored version recorded; DirectPart's page refuses automated reading, so its authors are not confirmed and its patent
look must be done before Phase 5 builds `mark.parts`.

*On the owner's computer, 18:36 to 18:37: `phase1_test.bat`, all 20 checks passed, from the connector alone.* Taken in;
tidied in Blender (0.65 m tall, on the floor); measured; looked at in clay and wire; the gate in Godot 4.7.2 on the
graphics card (10 stills, 5 s; the engine's own size 0.499 x 0.650 x 0.446 m, 15,000 triangles, 1 draw call); the
outline of every mark view agreed between Blender and Polysmith's own triangle map at 0.9999 or better; a line down one
leg on the front view landed on 83 triangles and is drawn on that leg seen from the right; rolled back to 00_in with
the tidy stage moved, not deleted. Looked at by eye: the stool stands at its size beside the 1.8 m figure; the
mark lies on the front leg's front edge. A small part of it landed on the back leg, which shows through in that column
of the front picture: the test picks its line from the outline by itself, and the lift followed what the picture
showed. **Phase 1's "Done when" is met.**

### Phase 2 · The head

Section 5.1, both templates, on the first test subject, with the portrait's lighting taken out before it is
projected (`mesh.delight` on one picture; the first workflow for the `picture.delight` ability is tested
and its licence read here) and `head.skin_detail` on the close-up head. Then `head.join`, `body.atlas` and
the rig step with our mesh kept (`body.weights_transfer`), onto that subject's existing body.

**Done when:** section 5.1's mark, and the head is on its body in the game engine in a close-up still under
the game's own light preset.

**Done note, Phase 2 (2026-12-10).** Gone as far as this session goes; **"Done when" is not met.** The whole head chain is
built and runs from end to end on the real subject (from the connector's operations, through `head_steps.bat`, on the
owner's computer: Blender 5.3 for the join, Godot 4.7.2 for the gate). Its measurements pass; the gate's look fails on three
named defects (below), which are the next session's work.

*The subject.* Chosen by the owner: an existing portrait, its existing likeness target (stage H1, made by the forge) and the
existing rigged body it was joined to there (Mixamo-named skeleton, 43 motions). Asset `head_subject1`; its paths are in
`local\head_subject.json` only.

*Built* (`polysmith\ops_head.py`, `polysmith\head\`, `blender\head_join.py`, `gate\gate_head.gd`, `gate\head_sets\head.json`,
`head_steps.bat`; page `docs\HEAD.md`):
- `head.new` (target, portrait, body in one asset), `head.landmarks` (H2: MediaPipe's 478 points, Tasks API with the fetched
  model, `templates\mediapipe_face\`, on Polysmith's own numpy renderer's pictures, cast onto the surface by the triangle map),
  `head.fit` (H3, H4: similarity on interior points, ICT's 100 identity shapes, Laplacian non-rigid fit coarse to fine; lids,
  inner lips, nostrils and ears masked; the skull kept where the target shows hair; eyeballs, teeth, gums and tongue rigid),
  `mesh.delight` (route `rule`, no ComfyUI), `head.bake` (H5: portrait projected by facing weight with a soft gate, target fill,
  the forge's seam rule, relief as a normal map; a 3:2 sheet, face 2048), `head.skin_detail` (H5b), `head.eyes` (H6: lids
  seated, each eyeball's depth set so the carried blink covers it, iris colour from the portrait, eye nodes), `head.mouth`
  (H7), `head.shapes` (H8: 51 ARKit shapes carried, browInnerUp and cheekPuff summed, tongueOut and 15 visemes by rule; each
  blink checked by looking), `head.join` and the weights transfer (B2, B4: collar from the skeleton, scale by the pupils'
  distance, chin on chin, neck eased into the collar, tone matched to the body's neck skin, weights by match and fill, two eye
  bones, the body's mesh, skeleton and motions kept), `head.gate` (H10: the head set at 1920 x 1080, then the head on its body
  under a game's own light preset), `head.export`, `recipe.head_only`.
- Ledger: `polysmith_head_fit`, `polysmith_head_bake`, `polysmith_delight_rule`, `polysmith_skin_detail`,
  `polysmith_head_shapes`, each with its patent look.

*Tested* (`logs\runs\20261210-212026_head_steps_756144` and the two runs before it): every step finishes. Fit: landmark
error 0.068 of the eye distance against the target. Shapes: all 52 ARKit names and 15 visemes on `Head`; both blinks leave no
eyeball showing; the jaw opens the lips; the teeth stay behind the lips. Join: 0 unweighted head vertices, the neck blends
Head, Neck and Spine2 at the collar, 43 motions kept. Gate: likeness against the portrait 0.041 of the eye distance in the
engine's own front still (the first run set the mark at 0.05); measurements pass; on the body under a game's own light
preset (made from that game's look profile into `local\gate_lights\`, never pushed).

*The look fails* (`gate.result` recorded on run `20261210-212131_head`): **dead eyes** (the iris fills the whole opening, the
cornea reads grey, the lid rims read as a dark band), **parts crossing** (the open mouth's inside shows as a white jumble),
**visible seam** (a step and a pale band where the neck meets the body; the target's hair colour on the neck's sides).

*Not built.* MakeHuman as the second template (section 5.1 asks for both, judged at the gate); H9 (the gameplay head and
its short shape list: `shapes.GAMEPLAY_SHAPES` is chosen, the decimation is not written); `body.atlas` (this subject's body
keeps its own sheet and the head its own; no rigger runs, so nothing forced one sheet); a ComfyUI workflow for
`picture.delight`; `phase2_test.bat` (the chain from the connector alone: `head_steps.bat` runs the same operations).

*Corrected on the way.*
- Section 5.1, H2: the template's own lid and inner-lip points cannot be found in a picture of it (the detector puts the
  eye ring millimetres low on lashes and a white eyeball, and the closed mouth's two lines coincide). They are placed by
  geometry on the template's opening edges; only the target's and the portrait's are detected.
- Section 5.1, H3: face-outline points are where a view's edge falls, not places on the face; on a long-haired target they
  land on the hair. They are never paired for a fit.
- Section 5.1, H8: turning each vertex's shape movement by its own neighbourhood tore the lips (the lip margin's rings take in
  the loosely carried mouth socket); the fit's one rotation and each ring's change of size are used. ICT has no tongueOut and
  no visemes: made by rule and listed as such.
- Section 5.1, H5: a generated target's fine surface is mostly noise: its relief is kept to a third, capped at 0.8 mm.
- Section 2: ComfyUI 0.44's own nodes include a Marigold V2 post-process step (depth, normals, albedo): the likely first
  workflow for `picture.delight` once a template, its model files and their licence are found and read.
- Removing a picture's light by a spherical-harmonic fit was not used: several patents claim that route (ledger,
  `polysmith_delight_rule`). Carrying expression shapes onto a person's face has a patent family in face tracking ("Online
  modeling for real-time facial animation", US 9,378,576 and four more): recorded in `polysmith_head_shapes`, claims unread.
- Shared files: `gate.run` should send the set `head` to `head.gate` (a fix for `polysmith\gate.py`, not made here: it is
  Phase 1's file).

*Added 2026-12-11 (second session). "Done when" is still not met: the three defects are fixed in code and checked on the
subject in Polysmith's own renderer, but the engine has not looked at them yet, and MakeHuman is not built.*

*Fixed* (the gate run `20261210-212131_head`'s three defects):
- **Dead eyes** (`polysmith\head\export.py`). In ICT the iris material is a whole inner ball (sclera, iris and pupil are
  painted on it) and the sclera material is the outer shell with the cornea's bulge. The old iris map painted the inner
  ball's whole front as iris with a 9 mm pupil, and its axis came from the iris part's mean, which is the ball's centre.
  Now: the centre a fitted sphere, forward the template's +Z turned by the eyeball's own rigid turn; the map by rule with
  white sclera, a 6 mm iris (0.42 of the ball's radius), a pupil 0.36 of that and a limbal ring; the cornea only a cap
  just wider than the iris. The kit's inner ball is wound both ways (about two fifths of its front faces inward, so the
  engine dropped them and the ball's far side showed through the pupil as a pale dot): every eyeball face is now wound
  outward, the normals are radii, the pupil's tube and the far side are black, the material double-sided. The lashes had
  a cut-out material and no map, so they drew as solid strips (the dark band): strands and their cut-out are now made by
  rule. The eye occlusion sheet is now carried, with its lid shadow made by rule from its geometry; the lacrimal fluid and
  the eye blend are still left out. The eyeball's size against the lid opening was right (the kit's own); the iris's was
  not.
- **Parts crossing** (the open mouth). The geometry was sound (teeth on the midline, carried with the jaw); the inside was
  lit like the face. Teeth, gums and tongue, and the mouth's socket now each get a map darkened by how far behind the
  front teeth each point lies.
- **Visible seam** (`polysmith\head\join.py`, `head.join`). The collar was raised to 0.742 of the way from Neck to Head
  because the head's neck was short, leaving the body's own pale neck between the two. Now the collar stays at the
  skeleton's 0.4 and the head's neck reaches it: below the throat it is eased onto the template's own neck (head.fit's
  aligned template: the wrap had pulled it toward the target's hair and collar, and it came out crumpled), stretched
  from its waist (so the template's flare goes below the cut), and conformed ring by ring to the body's neck section,
  its trapezius pulled in. The colour match had hit its 1.25 limit; it is now full at the collar, fading by the jaw, and
  the target's hair painted on the neck is repainted as skin. Checked on the subject: one tube meeting the collar in one
  colour (the face is darker than the body's neck, so the neck carries a gradient between them).

*Built.* `head.lod` (H9: the gameplay head by half-edge collapses onto the close-up head's own vertices, quadric error plus
how differently the ends move in `shapes.GAMEPLAY_SHAPES`, open edges, seams, borders, lashes, the lids' shadow and the
pupil kept; every shape and the texture carry over exactly; ledger `polysmith_head_lod` with its patent look), in
`recipe.head_only` between shapes and the join and in `head_steps.bat` as `lod`. On the subject: 11,760 triangles (skin
4,000 of 28,068; each eye 639; teeth 1,664, the 32 separate teeth stop it early; tongue 908), the blink, jaw and smile
still read, about 20 s. The lashes (2,160) are kept whole: the head is over section 2's starting 6,000 until the gate
says what can go. `phase2_test.bat` (`polysmith\connector\phase2_test.py`): the whole chain from the connector alone on a
fresh `head_p2test` asset.

*Not built.* MakeHuman as the second template (a loader for its base mesh from the add-on's data, its proxies fitted by
`.mhclo`, its 52 targets as shapes, before H2 can start); `body.atlas`; a ComfyUI workflow for `picture.delight`.

*Corrected on the way.*
- The shape checks' millimetres were in the fitted head's own units, which are the likeness target's (2.25 times real
  size here: the "94 mm" jaw opening was 42 mm). They are now at real size.
- Section 5.1, MakeHuman: 52 face units, not 54 (corrected there).
- Still to look at: the lower lip's margin tears at its corners in a wide jaw opening (seen in Polysmith's own renderer;
  the gate will say whether it shows).

*The gate on the fixes* (run `20261210-231041_head`, after `head_steps.bat shapes lod join gate`): measurements pass
(likeness 0.0405 against the mark 0.05); the look fails. Better: the eyes (white either side, iris and pupil of true size,
no dark band), the neck (reaches the collar in one shape, no pale band, no hair). Still failing: **parts crossing** at
`jaw_open` (a flat white sheet and a crumpled bright mass: the cavity maps are written but do not darken what shows);
**parts crossing** at `blink` (white and iris colour in a slit along each shut lid, new since the lids' shadow sheet was
carried); **visible seam** at `on_body_shoulders` (the repainted neck sides are flat pale patches with hard edges; a ridge
rings the neck's foot); **dead eyes** at `eyes_close`, lesser (the pupil reads as a grey disc with a pale dot; the lash
strands read as speckles).

*Added 2026-12-11 (third session). "Done when" is still not met: the gate run's four defects are found and fixed in
code and checked in Polysmith's own renderer, but the engine has not looked at the fixes; MakeHuman's head loads but has
not been through H2 to H10.*

*Found and fixed* (run `20261210-231041_head`):
- **Parts crossing at `blink`** (`head\shapes.py`). The blink check (`eye_showing`, used by `head.eyes` to seat each
  eyeball and by `head.shapes` to lengthen a blink that falls short) counted everything in the Head mesh as covering
  the eyeball, the lash cards included. Since the lashes became cut-out strands the cards hide nothing in the engine,
  and 13% and 26% of the eyeballs showed through the shut lids while the check said 0%. Only what is opaque covers now
  (each template names it: `eye_cover`). The eye occlusion sheet was not the cause: its vertices move with the blink
  (25 mm in the target's units, the lid rim 40) and the check never saw it.
- **Parts crossing at `jaw_open`** (`head\export.py`). The cavity maps were loaded (the engine's file has all nine maps
  on the right materials) and darken the colour; what showed was light the colour does not govern: a dark surface still
  takes the ambient light and still shines, and at the grazing angles inside a mouth almost as a mirror does. Each
  cavity material now carries a second map (occlusion in red, roughness in green, glTF's own slots): no ambient light
  and a fully rough surface where no light reaches. Not settled by looking in the engine yet; the gate now draws each
  part alone (below), so the next run says which mesh is the white sheet if any still is.
- **Dead eyes at `eyes_close`** (`head\export.py`). The grey disc: the pupil's black lit by the engine (the same as the
  mouth): the eye's map now has the second map too, the pupil, its tube and the ball's whole back half without ambient
  light and fully rough. The pale dot: the pupil's own patch of the map has an empty middle (no face uses it) that was
  filled with the sclera's white and reached the pupil through filtering; every map's islands are now carried past
  their edges. The speckled lashes: the kit's lash cards hold each lash root to tip across six thin bands of v with
  empty texture between them (`export.lash_map` had drawn a strand inside each band, so every segment was its own
  dash); each lash is now drawn across a whole layer (the layers found from the geometry), about 0.15 mm wide.
- **Visible seam at `on_body_shoulders`** (`head\join.py`). The ridge: the ring-by-ring conform put each vertex onto
  the body's neck section, which folds any part of the surface that runs across the neck (the template's trapezius, the
  nape) into a crumple; and the template's neck is cut on a slant, so its foot behind stopped 8 cm above the collar.
  Now the foot is brought down to the collar all the way round (the drop spread up the back of the head, the face
  held), only the collar's band is put on the body's section, and the rest of the neck follows by a smooth (harmonic)
  displacement, the trapezius drawn in by a smoothed pull. The flat pale patches: the repaint was a hard yes-or-no mask
  in one flat colour; it is now a soft hair score, the skin round each patch carried into it (its own light and shade),
  laid on feathered. Checked in Polysmith's own renderer: one smooth tube from the throat to the collar, closed behind,
  the neck's tone continuous.

*Built.* The gate's head set draws, for jaw open, blink and the open eyes, each mesh and each named material alone and
the whole unlit, at half size, in the run's `parts\` folder, and records every material as the engine loaded it
(`materials_loaded` in `judged.json`): a defect is found by where it is. MakeHuman's head as a template
(`polysmith\head\template_mh.py`, `template.load("makehuman")`): the base mesh cut below the neck, the eyes, teeth,
tongue, lashes and brows fitted by their `.mhclo` files, the 52 face units on every part; checked in Polysmith's own
renderer at rest, jaw open, blink and smile.

*Not built.* The head stages on MakeHuman's head (they name ICT's parts: its mouth socket, eye sockets and two eye
shells, which MakeHuman has none of: the inside of its head is open behind the lips and lids); so MakeHuman has not been
judged against ICT. `body.atlas`; a ComfyUI workflow for `picture.delight`; `phase2_test.bat` was not run (the chain is
not finished).

*Corrected on the way.*
- Section 5.1, MakeHuman: "the Blender add-on is already installed" holds for the owner's own Blender, not for
  Polysmith's (its user folder under `local\` has only QRemeshify). None is needed: the base mesh is read as a file,
  fetched pinned from the add-on's repository (`templates\makehuman\SOURCE.json`, ledger `mh_base_mesh`, CC0).
- The ledger's `mh_faceunits01` said 54 shapes; it is 52.
- Shared file: `gate.run` should still send the set `head` to `head.gate` (Phase 1's `polysmith\gate.py`, not changed).

*The gate on those fixes* (run `20261211-005451_head`, after `head_steps.bat eyes mouth shapes lod join gate`):
measurements pass (likeness 0.0396); the blink closes with no slit (lengthened 1.25 and 1.41 after the eyeballs went the
most 4 mm back); the lashes read as lashes; the neck is one smooth tube with no ridge or patches. Still failing, found
with the new part-by-part stills and fixed in code, not yet seen by the engine:
- **The neck read as a long strained stalk** (the owner's word: painful). The generated body's own neck is long, the
  head was set on the body's chin, and the neck was made the body's thin upper neck. Now the chin goes no higher than
  10 cm over the neck joint (at 1.70 m), the collar is cut low (0.15 of the way to the Head joint, into the clothes) with
  the head's neck reaching 15 mm under it, and the band is never thinner than the head's own neck at the throat less a
  tenth; the pull that drew the whole neck in is gone. Checked in Polysmith's own renderer on the body.
- **The open mouth and the pupils read grey**: unlit, both are dark (the maps are right); lit, every dark surface took
  the key light, because the engine's shadow reaches 100 m by default and its texels are centimetres wide, so nothing
  inside a mouth is ever in shadow. The head set now sets how far shadows reach (`shadow_max_distance_m`, 4 m).
- **The pale dot in each pupil** shows unlit too: a line of sight through the pupil, which is a hole into the ball, meets
  the eye socket's lining inside the eyeball 28 mm back (the ball had been set deeper). `head.eyes` now moves the
  socket's back out of the ball (`shapes.clear_sockets`), starts each run from head.fit's eyeball places (a second run
  had pushed them back a further 4 mm), and the eye's empty map is black.
- The lashes were pale grey at a grazing angle: fully rough now, and darker.

*The gate on those* (run `20261211-020332_head`): measurements pass (likeness 0.0417). Passed by the look: the blink,
the open eyes (the pupil dark, no pale dot), the upper lashes. Still failing: the open mouth's lining a grey sheen even
in shadow (unlit it reads right: the lining is now unlit, `KHR_materials_unlit`); the lower lashes a fan of strokes on
the cheek (now short and sparse); the neck still long and thin on the body, and the body's cut clothing shows as a flat
edge at the shoulders (the neck is now never narrower than 1.6 pupil distances; the flat cut edge is the next fix).

*Run `20261211-024817_head`* (`join gate` only). The head set draws the gameplay stage's model (`head.lod`), so the
export's changes need `lod` again before the gate sees them; on the body: the neck at a natural length (chin 8.6 cm over
the cut) but thin. Each ring below the throat is now widened to at least 1.8 pupil distances (about 11 cm).
MakeHuman's first run (`head_steps.bat mh ...`): landmarks and fit ran on MakeHuman's head; the next step stopped,
because the object lane (Phase 5, `things_colour.py`) registered its own `mesh.delight` and took the name. The head's
step is now `head.delight` (section 5.1's H5 names `mesh.delight`: read it as `head.delight` for a portrait).

*Both templates through the gate* (runs `20261211-033248_head`, ICT, and `20261211-034658_head`, MakeHuman, the first
time MakeHuman went from landmarks to the gate). ICT: measurements pass (0.0414); the blink, the eyes and the upper
lashes pass the look; the open mouth's grey is the gums and tongue lit (the lining alone, now unlit, reads dark): the
teeth, gums and tongue are unlit too now. MakeHuman: likeness 0.0368, better than ICT's; the measurements fail on four
missing shapes (jawLeft, jawRight, mouthLeft and mouthRight were renamed jaw_L and so on by the unit-name rule; fixed)
and the blinks (60% of each eye still showing): its eyeballs were seated by the eye cups made for it, which follow the
skin loosely, and came 30 mm (the target's units) forward of the lids. A template whose cups are made, not fitted, now
seats its eyeballs by the lids round them (`eye_seat: lid_ring`).

*The gate decides the template* (runs `20261211-042513_head`, ICT, and `20261211-043316_head`, MakeHuman, both judged
with `gate.result`). Both pass their measurements (likeness: MakeHuman 0.0351, ICT 0.0414, mark 0.05). ICT passes the
look on everything but the join: the open mouth (dark inside, the teeth, gums and tongue unlit), the blink, the eyes, the
lashes, the smile and the visemes; it fails on a **visible seam** at `on_body_shoulders` (the neck reads long and thin
over the body's flat-cut clothes at the shoulders) and **melted detail** at `front` (the nostril wings show as
hard-edged rings). MakeHuman fails on **dead eyes** (a white rim under each lower lid, flat lash cards), **parts
crossing** at `blink` (the pupil through the shut lid), a **visible seam** (its neck is short, the collar was raised and
the head sits on the clothes) and **stretched texture** (a grey patch by the nostril). The gate's answer: **ICT is the
template**; MakeHuman stays loadable and runs the whole chain (`head_steps.bat mh ...`). "Done when" is not met only on
ICT's join at the shoulders and its nostrils; `phase2_test.bat` waits for them.

*MakeHuman through the stages* (built after that run, not yet run on the owner's computer). The head stages now take a
template's own parts instead of ICT's names: a part a template lacks is empty (`template.faces_of`), the part order is
the template's (`part_order`), the eye's centre is fitted without an outer shell where there is none, and the export
reads what each material is (`material_roles`) and which keep their own pictures (`material_textures`). MakeHuman's
head gets what it lacks, made in `template_mh`: a dark bag round the teeth and tongue open toward the lips and a dark
cup behind each eye, each following the shapes of what is nearest it. `head.new` takes `template: makehuman`;
`head_steps.bat mh ...` runs the steps on a second asset of the same subject (`head_subject1_mh`), so the two templates
are judged side by side. Checked here: the template loads, its head writes as a .glb (20,292 triangles, 52 shapes on
Head), its blink covers the eye, its skin sheet maps. Its landmarks need MediaPipe, which this machine cannot fetch.

*Added 2026-12-11 (fourth session). "Done when" is still not met: every defect the gate named on both templates is
found and fixed in code and checked in Polysmith's own renderer on the subject, but the engine has not looked at the
fixes (they need `head_steps.bat fit bake skin eyes mouth shapes lod join gate` on each template, then
`phase2_test.bat`). The runs read: `20261211-042513_head` (ICT) and `20261211-043316_head` (MakeHuman), as judged, and
`20261211-045003_head` and `20261211-045440_head`, the whole chain run again on both after "MakeHuman through the
stages" (unjudged; the same defects). `phase2_test.bat` had also run (`head_p2test`, gate run `20261211-050138_head`,
waiting for a look, the same code as `20261211-045003_head`): it reaches the gate from the connector alone.*

*Found and fixed, ICT:*
- **Visible seam at `on_body_shoulders`** (`head\join.py`, `blender\head_join.py`, `head.join`). Found by drawing
  the body alone in Polysmith's own renderer: the body's shoulder joints are at 1.38 m and the collar's cut at 1.44 m,
  so the flat cut never touched its shoulders; what stood round the neck to the cut, 36 cm across, was the body's own
  long hair hanging from its head over its neck, shoulders and back, sliced flat. The new neck rose out of that box's
  lid, and with no shoulders sloping up to it the eye read the whole height as neck. Under the hair, the body has its
  shirt in front (shoulders, trapezius, a round neckline) and nothing behind (the hair is its back's only surface), so
  the hair cannot simply go. Now: the body's hair is found by colour, grown over the mesh from its scalp (a badge of
  the same colour on the chest is not taken), and left out of every measure of the body's neck and chin, of the tone
  match and of the weights; the body is cut 1.5 cm above its shoulder joints within 30 cm of the neck (the arms are
  never touched), its hair over its front is taken off, and a yoke closes the shoulders: from just inside the head's
  neck 2 cm above its foot, out and down to the body's outer surface, steep by the neck and flat by the shoulder (as a
  trapezius runs), then a short apron over the cut edge, in one colour of the body's own clothes (one point of its own
  texture, so its own material and light) and weighted from the body's nearest skin or cloth; the head's neck below
  the yoke is drawn in under it (its foot flared through the yoke's steep start). Blender takes those faces off by
  where their middles lie, and joins the yoke into the body's mesh; if fewer than half the faces are found it cuts flat
  at the collar as before and makes no yoke. Across, the head is now centred on the Neck and Head joints (the ring's
  middle, measured without the hair, was 3 cm off). Checked on the subject: the neck grows out of the yoke, the
  shoulders slope down to the arms, no flat edge from the front, side, back or three-quarter.
- **The target's hair on the neck** (`tone_match`): with no body skin at the collar (hair there) it returned before
  repainting the hair painted on the neck, which showed as dark streaks down its sides. It now repaints it toward the
  face's own skin and leaves only the colour match out.
- **Melted detail at `front`, the nostril rings** (`head\fit.py`, `head.fit`; `head\bake.py`, `head.bake`). The fit,
  first: the target's wing landmarks lie up to 8 mm inside the template's, and pinned vertex by vertex in that tight
  fold each wing's outer wall went inside its nostril's inner wall (3,680 pixels of the inner walls showed from the
  front, against none on the template): in the engine a flap with a hard rim, its inside showing, and a cast shadow.
  Neither a softer pull nor a smooth (harmonic) displacement cured it (120 and 86 faces still over). Now the nose's base
  within 0.22 of the eye distance of its landmarks moves as one piece (an affine map fitted to how its outer ring moved:
  it can narrow, as the target's nose is narrower, and cannot turn a face over), going over to the wrap's own result
  through a blend of shape, not position (Laplacian coordinates, the region's edge held; a blend of positions left a
  crease round the region) over the next 0.16. On the subject: 45 pixels of inner wall from the front, no crease, the
  landmark error 0.0668 (it was 0.068). The bake, second: under the nose the portrait sees nothing, and the target's
  texture there (a smear) met the portrait's skin along a hard line. The portrait's own skin is now carried into what it
  cannot see from the nearest it does (finest first), the target's colour kept only far from anything seen or where it
  is not skin; and no relief on the nose's base (the target's surface differs from the template's kept form there, and
  printed as a ring).
- **The lower lashes**: drawn alone in the engine (`parts\eyes__Head_Lashes.png`) they are short, sparse and along the
  lid, as they should be. The pale strokes under each eye were painted on the skin: the portrait's eye whites and
  waterline, projected onto the template's lids, which sit a little outside the portrait's openings (and white chips at
  the inner corners, and on one lower lid the iris). `head.bake` now takes nothing from inside the portrait's eye
  openings (grown by 2.5% of the outer corners' distance); those texels take the carried skin.

*Found and fixed, MakeHuman (the second template, to the same standard):*
- **Visible seam**: its neck flares from the throat (8 cm at the throat, 13 to 18 cm 3.5 cm lower: its cut takes in the
  trapezius), so its narrowest ring was the throat itself; stretching from there could not reach the collar, which went
  up to 0.81 of the way to the Head joint. A neck whose narrowest ring is in its upper half is now kept whole and drawn
  in to a tube (at most 1.15 times the throat, never under 1.8 pupil distances); the collar stays at the skeleton's 0.15
  (stretch 1.57); the yoke above does the rest. ICT is unchanged by this (its narrowest ring is at its foot).
- **Dead eyes** (the white rim under each lower lid, the glassy ring): its made eye cups, half shells at 1.15 times the
  eyeball's radius, put a ring wider than the eye at the ball's middle, which on this head is in front of the lid skin;
  drawn in the pink lid-lining material, they showed round each eye. The cups now sit behind the ball's middle (from
  112 degrees back, 1.06 times its radius), are kept 2 mm inside the skin, and are dark (a template says
  `eye_socket_material: inner`). Its brow cards are left out of what is written (the portrait's brows are painted on;
  the card laid a flat second brow with a hard edge over them); its own lash picture is cut at 0.55, not 0.3, so it
  draws strands, not a filled card.
- **Parts crossing at `blink`** (the pupil through the shut lid): the closed left lid folds, and the folded faces turn
  their backs to the camera. The engine draws the skin one-sided, so they hide nothing; the blink check
  (`shapes.eye_showing`) counted them as covering (0.2% showing; one-sided, 33%). It now counts only faces toward the
  camera, so `head.eyes` sets the eyeball's depth and `head.shapes` the blink's length against what the engine will
  draw (ICT's numbers are the same either way: its lids do not fold).
- **Stretched texture by the nostril** (the grey patch, there at rest as well as at `jaw_open`): its made mouth bag,
  sized from the teeth's bounds, came out through the skin under the nose and at the mouth's corners, and its dark
  unlit inside showed on the cheek. Every vertex of a made shell is now kept 2 mm inside the nearest skin; on the
  template the bag shows only inside the open mouth.

*Built.* The head set draws the join part by part on the body (`body_parts`: from the front and the side, the head's
meshes alone, the body alone with its cut edge and the yoke, the whole unlit), in the run's `parts\`.

*Not tested.* The engine has not drawn any of these fixes; Blender has not run the new cut and yoke (its script is
checked for form only; the faces it takes off are matched by place, with the flat cut kept as the fallback). Asked of
the owner: `head_steps.bat fit bake skin eyes mouth shapes lod join gate`, the same with `mh` first, then
`phase2_test.bat`.

*Corrected on the way.*
- Section 5.4, B2: the body is not cut at the collar when it wears its own hair (corrected there).
- Shared file, fixed at the owner's word (Phase 1 has no owner now): `gate.run` hands the sets `head`, `hands`, `body`
  and `hair` to `head.gate`, `hands.gate`, `body.gate` and `hair.gate`, the rest of its input with them
  (`polysmith\ops.py`, `PHASE_SETS`; `gate.py`'s message for an unknown set says so). This also answers Phase 3's note
  about `hair`.

*The gate on those fixes* (runs `20261211-130923_head` ICT, `20261211-131307_head` MakeHuman, and phase2_test's
`20261211-132502_head` on `head_p2test_2`, the chain from the connector alone; all judged with `gate.result`).
Measurements pass on all three (likeness: ICT 0.0361, MakeHuman 0.0315, mark 0.05). Blender took off all 11,854 faces
by place and made the yoke; 43 motions kept, no unweighted head vertex. ICT passes the look on the nostrils (no flaps,
no rings), the open eyes, the open mouth and the blink's cover. It fails on a **visible seam** at `on_body_shoulders`:
the hair box is gone, but the yoke read as a cape: its edge was set by the hair curtain's width (wider than the
shoulders) and its apron hung outside the body as a ledge. And **dead eyes** at `blink`: pale lower-lash strands under
each shut eye. MakeHuman fails on **parts crossing** (its fit folds the skin round its eyes and mouth, faces turned
away, and its dark cups, its mouth bag and its teeth come through as black shards and the grey patch under the nose)
and a **visible seam** (its neck reaches the collar now, at the skeleton's 0.15, but reads long and thin).

*Fixed since, not yet seen by the engine:* the yoke's edge takes the body's own clothed surface wherever there is one
(the hair's only where it is the only surface, behind) and tucks 2 cm in and down into the body instead of hanging an
apron; hair lying over the clothes is taken off at the sides as well as in front (never behind: there it is the back);
the neck's hair clean-up, with no body skin to match, aims at the face's skin, not the head's own colour at the collar
(which there is partly hair).

*Tried and taken out:* for MakeHuman, carrying its lids and lips as pieces (as ICT's nose base is) and leaving its lid
and inner-lip contours out of the landmark pairs; neither removed the folds (checked in Polysmith's own renderer), so
its fit is as it was. MakeHuman's fold round the eyes and mouth is the next work on it; ICT is the template.

*Build F, block A (done 2026-12-12, on the processor; the engine and Blender have not run it).* The eyes at rest are
measured from the head's own file (`polysmith\head\eyes_match.py`: opening, white above and below the iris, gaze, by an
id-buffer render with the iris drawn as the export paints it) and made to match (`head.eyes` turns each inner ball until
its painted iris looks along the eye, then converges both on a point 1.5 m ahead; `head.shapes` sets the lids from the
portrait's own cover and matches the sides; the export's eye axis comes from the outer shell). Ears, jaw and neck are
judged by local similarity, colour against the cheek and torn relief (`polysmith\head\leftovers.py`, in `head.gate`);
`head.fit` carries the template's ears as one piece (its old box caught 16 vertices of one ear), `head.bake` keeps side
hair off them, lays the brow's relief whole or not at all and feathers the relief's edge. On the first subject the old
head fails each by name (gazes 9.4 degrees apart; ears 34 mm off; 96% and 57% of ears' and neck's texels off-tone; relief
torn 2.9 per 100) and the new chain passes each (2.3 degrees; 0.6 mm; 0.08% and 0.04%; 0.0). `tests\test_buildf_head.py`
passes. *Not run:* the engine's stills, MediaPipe (the lids' portrait cover was read from landmarks already on file), the
second template's chain (A4 is judged only by `finish_test.bat`). K18's lacrimal and eye blend: added later the same
morning (under Phase 8).

*Build R, block R1 (2026-12-12):* the head's shape now comes from the portrait first (`head.fit route: portrait`), its
stills are judged as pictures (`head.judge`), and its bake settles the lids, the bare scalp and the unseen sides; see the
Done note under "Build R" in section 12. The head does not yet read as the portrait.

### Phase 3 · The hair lab

Section 6, R1 to R10, shell first (it helps every character at once), then flow, strands and cards on the
same subject.

**Done when:** section 6's mark.

**Done note, Phase 3 (2026-12-11).** Built in full, R1 to R10; run from the connector's operations on the test subject's
hair, with one set of marks (a parting) and no hand edit, up to the gate's numbers, which pass; then on a second,
braided subject, whose numbers pass too (below). **"Done when" is not met yet**: the engine's look, the braid swaying in
the engine and a curly style are still to show.

*Built* (`polysmith\ops_hair.py`, `polysmith\hair\`, `blender\hair_curves.py`, `gate\gate_hair.gd`,
`gate\hair_sets\hair.json`, `hair_steps.bat`, `tests\test_phase3.py`; page `docs\HAIR.md`): `hair.new` (a hair asset from
a head asset; the head asset is only read), `hair.split`, `hair.shell`, `hair.flow`, `hair.mark`, `hair.field`,
`hair.strands`, `hair.curves`, `hair.cards`, `hair.bones`, `hair.fallback`, `hair.route`, `hair.gate`, `recipe.hair`.
Ledger: `polysmith_hair_split`, `_shell`, `_flow`, `_field`, `_strands`, `_cards`, `_bones`, `_fallback`, each with its
patent look where one is needed; the strand method's patent look recorded on `strand_method_2608_13679` (the owner's two
searches of 2026-12-10; a web search is not a patent database; applications from the last 18 months cannot be seen by
anyone). The research ledger's new section 6.4 has the pieces read and the searches.

*The patent look turned something up.* Searching the older pieces (orientation fields and strand growing) found two US
patents from one university group, both claiming *single-view* image hair modelling: US 9,792,725 B2 (Chinese priority
2013) and US 9,367,940 B2. Their claims were not read in full and nothing here judges them. Polysmith's method works from
six renders of a generated mesh with marks, not from one photograph; whether that matters is the owner's call.

*Tested here* (this shell has no Blender, engine or ComfyUI), on the subject's hair asset `hair_<head asset>`:
- R1: 29,180 of the target's faces are hair, one piece (20 small pieces dropped, 0.4% of the area); the open edge at the
  head tucked under the scalp; 1,750 scalp vertices; hair 13 mm thick over the scalp (median), 44 mm at the 90th.
- R2: 5,000 triangles, 1024 texture; within 0.4 mm of the split (95th percentile); about 95 s.
- R3: six views, coherence 0.51 to 0.65 from the target's own colour; the back view runs within 25 degrees of vertical.
- R4: one parting line on the top view, 120 triangles.
- R5: 5,656 surface, 2,939 inside and 1,730 scalp points; 92% of the surface seen; 98.4% of it runs down; signs set by
  rule at 99.9%; the volume keeps the surface's answer at 0.99; 21 s.
- R6: 1,441 strands from 1,500 seeds and 1,214 more where none passed; 98.8% of the field has a strand within 5 mm;
  8 degrees of turn a centimetre (straight); about 50 s.
- R7: 220 strips (56 crossed), 31 shared textures in a 1024 x 2048 atlas, a 3,030-triangle cap; 14,654 triangles with
  the thin shell; each strip wound the way it faces.
- R8: 8 chains (0.06 to 0.34 m), 49 bones, colliders for the skull, neck and both shoulders (the shoulders from the head's
  body's arm joints).
- R9: afro01 put on the head by the eyes and pushed out of the skull (117 vertices); looked at in Polysmith's renderer:
  centred and sitting on the skull. Rolled back after (kept under `_moved`): the subject's hair is straight.
- R10's numbers on the bones stage: scalp showing 0.016 (the hairline's 5 mm band left out), strips seen edge-on 0.17 at
  worst, overdraw 16 at the 95th percentile, Hair 5,000 and HairCards 9,654 triangles: all within the set's limits.
- `tests\test_phase3.py`: 4 quick tests on those files pass.

*Not tested here, and why.* Blender's hair curves (`hair_curves.blend`), the engine's stills with spring bones, and the
picture-model source for R3 need the owner's computer: `hair_steps.bat` runs the curves and the gate; `hair_steps.bat
flowedit` sends the six picture-edit jobs (it asks first). The Godot script uses the 4.4+ spring-bone classes by name and
says so in its notes if they are missing.

*Fixed on the way.* The target's .glb splits vertices at texture seams: the split first found 427 pieces; topology is
now read on welded positions. Hair below a bust's open neck was left out (the nearest skin's normal says nothing that far
from the head): anything over 25 mm from the head counts as outside it. A brow's tail was taken for hair: the brow band
is left out. Strips were wound facing in (they would light dark from outside): wound the way they face. Two volume points
came out of the solve with no direction: they take their nearest neighbour's. Strand tracing rebuilt its search tree
every step (three minutes and more): built once.

*The braided subject (added the same day).* Hair gathered into a braid over one shoulder: ash-grey at the crown, gold
in the braid (close to the skin's own colour), over a dark top nearly the hair's darkness. The first split took the grey
crown for skin and the top for hair. Changed, for every subject: skin is learnt from the cheeks and forehead and judged
by chroma as well as colour (grey is not skin however light), leniently over the crown; hair grows outward from the skull
through faces of like colour; marks can be put on the target before the split (`hair.mark` `on: target`, roles `hair`
and `not_hair` added beside `braid` and `tie`), forcing faces in or out; the pieces holding seeds or marks are kept, not
only the largest; the bust's flat cut is never hair; the scalp stops at the nape's line and at the hairline on the face.
Strands are pushed back under the surface and stop past its open edge, when they stall, and when they go round in a
loop (a third of the first run's strands had run to the length limit circling; the curl figure read 66 degrees a
centimetre until they were stopped). The shell is kept 1.5 mm off the skin and the thin shell 0.8 mm. Fewer strips for
less hair (by the split's area). A braid's chain runs down the braid's middle and the root zone is only the chain's
first fifth (the braid had been weighted to the head). The strips' and cap's vertex colour carries the hair's own colour
where it lies over an atlas in its light colour (the braid had come out the crown's grey). The gate counts only scalp
facing the camera (the template's eye openings showed the inside of the back of the scalp). Marks: the braid, five
`hair`, six `not_hair` on the target, a parting on the split. Numbers on the bones stage: scalp showing 0.012, edge-on
0.17, overdraw 12, Hair 5,000 and HairCards 9,280 triangles (132 strips); 55 bones (the braid's chain 0.26 m, its
vertices on it); strands turn 10 degrees a centimetre, route cards. The first subject run again after these changes:
scalp showing 0.005, edge-on 0.17, overdraw 11, turn 5 degrees. `tests\test_phase3.py` not run again (the owner's
credits): it takes the newest hair asset.

*The first engine look (the owner's full test run, same day).* The braided subject's stills came back wrong: the crown
bare, strips flung across the face, the hair hanging off the back like a lowered hood. The file's binding was right
(every joint's world matrix times its inverse bind is the identity to 1e-8); the springs were not. The head collider
was the skull's median radius from eye height (135 mm) and most chain joints started inside it, so the engine threw
them out at the first frame; and two chains were the mean of strands on opposite sides of the head, a line through the
skull. Fixed: a chain is now the member strand nearest the mean, and every collider is shrunk until no joint starts
inside it (the head's to 78 mm and 59 mm on the two subjects). Also fixed from that run: a parting given on an earlier
split is now given again on a new split by itself (the first subject's full chain stopped at `hair.field` for it);
`hair_steps.bat` adds the steps a step waits on (a new subject's head fit, and the chain up to the asked step); the
gate's scalp share says so if it found no scalp at all. The stills need taking again.

*The second engine look (three subjects).* Still wrong on all three: crowns bare, the hair swung down off the skull.
Two causes, both fixed. The springs swung every chain from its first joint, so the hair lying over the crown hung under
gravity: a chain now swings only from its first joint 20 mm off the scalp, and every vertex within 25 mm of the scalp
follows the head (blending out over 20 mm more). A fifth to a quarter of the shell's faces were wound inward, which an
engine culls: the shell is now wound and its normals turned away from the head. The third subject (loose vintage waves,
over a dark dress, a candle flame baked into the model behind her, and a model open at the back of the skull) needed
more: six `not_hair` marks (dress, flame); the scalp now also takes skull the model has no surface near (the cap covers
it) and is closed over small holes; split patches the hair mostly surrounds are taken in; the shell holds only its
open edge at the head, and where edge collapse stalls on folded locks the shell is merged on a grid (vertex clustering,
1993) to its budget. The gate's scalp share now looks through cut-out strips to what lies behind them (it had counted
the cap behind a strip's gap as bare). Numbers on all three pass: scalp showing 0.000, 0.000 and 0.003; the waves turn
17 degrees a centimetre, so the route is cards, not the library. The braided subject's glasses are marked `not_hair`.

*Where it stopped, and what "Done when" still needs.*
1. `hair_steps.bat` on the owner's computer: the curves, then the gate's stills, then a look (`gate.result`).
2. The braid swaying in the engine (its chain and weights are made; `hair_steps.bat subject=NAME curves gate`), and a
   curly subject (the owner's pick): a curly style is routed to the library by rule (built: over 35 degrees a centimetre or coherence under 0.25;
   not yet shown on a real curly target).
3. Shared file, not changed: `gate.run` with set `hair` should send to `hair.gate` (as with `head`; Phase 1's
   `polysmith\gate.py`). `polysmith_look`'s `flow` shading still says it comes with Phase 3: `hair.field`'s picture is
   that look for now.

*Build F, block F (2026-12-12; partly done).* After reading the newest stills of all four subjects: the cranium under a
full head of hair is hair whatever the generated model painted it (`split.cranium_hair`; its skin-like texels take the
nearest hair colour), and bare is judged against the portrait too (`likeness`, above the eyes, from the portrait's own
camera with its error given away, limit 0.15): the old stills fail it by name on the wavy subject (0.28) and the braided
subject's hairline (0.18) and pass the first subject. On the processor the wavy subject's new chain comes to 0.22 (the
model's own bare 0.23, passing): better, not fixed. Long panels are stiffer and slower by their length and swing from
their second joint; ringlets stand 10 mm apart and 60 mm long on the crown over a darker, matt shell; the ringlet method's
patent look is recorded. `tests\test_buildf_hair.py` and `tests\test_phase3.py` pass. *Continued the same morning*
(the Build F note says it whole): F2's hairline strips, the crown held over thick hair (the curl subject's drop back
under its limit), F4's ringlet tile from Blender, F5's strand-first route; the wavy subject then passes every number on
the processor. *Open:* F3's parting seam. *Not run:* the engine and Blender on any of it (`finish_test.bat` runs
`recipe.hair` and the Hair set on all four subjects).

**Done note, build R block R4 (2026-12-12).** The hair lane's R0.7 reads, the strand-first principal route with a dark
matt cap and no kept shell, the natural hairline, curls from the groom, the gate's shadow twin and the delivery's hair
pick-up; not yet better than the old route on three of four subjects. See the note under "Build R".

### Phase 4 · Hands, weights, the whole person

Sections 5.3 and 5.4; the rigger comparison; twist and helper bones (`body.correctives`); one baked-cloth
motion on a long garment (`body.bake_sim`); `recipe.run person_principal`.

**Done when:** section 5.4's mark.

**Done note, Phase 4 (2026-12-11).** Everything in the phase is built and runs on the processor from the connector's own
door (`python -m polysmith.ops`) on Phase 2's subject's body; the stages that need Blender or the engine are written and
wait for `phase4_test.bat` on the owner's computer. **"Done when" is not met, and is not forced:** section 5.4's mark
needs the head's look to pass (Phase 2's gate, another session's) and the hair (Phase 3, another session's); and a gate
pass at both levels needs the engine's looks, which nobody has given yet.

*Built* (`polysmith\ops_body.py`, `polysmith\hands\`, `polysmith\body\`, `gate\gate_body.gd`, `gate\body_sets\`,
`gate\polysmith_correctives.gd`, `blender\body_cloth_sim.py`, `blender\body_fit_motions.py`, `templates\makehuman_hand\`,
`phase4_test.bat`, `build_dembones.bat`; page `docs\BODY.md`):
- Hands N1 to N5: `hands.find` (skeleton, else the mesh alone), `hands.graft` (MakeHuman's CC0 hand with its own rig's
  tested weights, placed on the body's own finger bones through the template's skinning, the body's skeleton and motions
  kept, the wrist bridged in the hand's material), `hands.skin` (MakeHuman's skin picture re-toned to the body's skin),
  `hands.poses` (eight poses by rule, as clips and `poses.json`), `hands.gate` (the Hands set).
- The body B1 to B9: `body.new`, `body.join_head` (head.join's own steps on this body; the head asset only read, its
  weights never made twice), `body.atlas` (the forge's sheet copied for an unskinned body; a skinned form of our own),
  `body.rig` (routes comfy: Make-It-Animatable or UniRig by the forge's proven request, sent only on a yes; and file:
  SkinTokens, Puppeteer or anything), `body.rig_compare`, `body.weights_transfer`, `body.weights`, `body.correctives`,
  `body.bones`, `body.bake_sim`, `body.motions`, `body.lod`, `body.gate` (the Body set: poses with the correctives set by
  their rules, close-ups, the walk and the run played by the engine), `recipe.person_principal`.
- Dem Bones: the library only, through Polysmith's own C interface (`polysmith\body\native\dembones_c.cpp`, ctypes in
  `body\dembones.py`); `build_dembones.bat` fetches its pinned headers and Eigen 3.4.0 (asking first) and compiles with
  Visual Studio's compiler or MinGW's g++. It built cleanly here (g++ 11.4, Linux; no warning).
- Ledger: `mh_rig_default`, `eigen`, `polysmith_hand_graft`, `polysmith_finger_poses`, `polysmith_body_weights`,
  `polysmith_pis_refine`, `polysmith_correctives`, `polysmith_cloth_chains`, `polysmith_bake_sim`, `rigger_other`;
  patent looks for the correctives and the pose-interpolation refinement; `mukai_helper_bones` and `dem_bones` updated.

*Tested here* (on a test-only copy, `work\person_p4`, of the subject's own rigged body: 52 bones, 43 motions, T-pose):
- The graft: both hands in 17 s for the whole body; knuckle fit 6 and 9 mm; 3,136 and 3,145 hand triangles; finger bones
  turned 10 to 47 degrees onto the body's (its fingers rest curled); a clean fist, point, grip and spread on each hand in
  Polysmith's own renderer. Knuckles lose at most 0.12 of their volume (fist); no fingers cross (the medium grip's thumb
  crossed the middle finger at first: fixed, the grips' thumbs brought less far across).
- Weights: 3,661 template vertices held; the seam and smoothing pass kept (the body set's worst losses 0.04 to 0.29, as
  before). The pose-interpolation refinement, measured: from the abstract alone it moved the flesh onto bones that hardly
  turn (every joint "lost" nothing because nothing bent), and limited to each vertex's own bones it lost more (arms up
  0.14 to 0.42). It stays off; its patent look found two granted patents on the same idea (below).
- Correctives: four twist bones and ten helper bones (the right knee's two dropped: driven by their rule they were no
  better than plain skinning). Against dual-quaternion skinning the elbows' error went 4.3 to 2.5 mm, the shoulders'
  2.6 to 1.6, the left knee's 6.3 to 4.6. In the body set's poses: twisted forearms lose 0.07 (was 0.16), elbows bent
  130 degrees 0.22 (was 0.29), arms up 0.08 (was 0.13), knees 0.21 (was 0.26); no pose got worse. In the motions: a punch's
  elbow 0.26 to 0.16, picking up a table 0.17 to none.
- Motions: a finger pose layered into each of the 43 motions by its kind; ground speeds walk 0.84, jog 5.0, sprint
  7.2 m/s (the forge's fitter had 0.96, 5.27, 8.11); a planted foot strays 0.14, 0.06, 0.11 of that (limit 0.35).
- Atlas: body and hands on one 4,096 x 2,048 sheet (the hands' column a quarter of it). Rig carry and the comparison on
  the subject's own rig: 20,343 of the welded vertices matched, 1,504 filled (the new hands, which the rigger never saw).
- Dem Bones on the subject's hips and thighs in the walk (21,272 vertices, 24 frames, 8 bones): 10.8 mm.
- `tests\test_phase4.py`: 3 quick tests pass (the hand template; both hands grafted and a clean fist, point and
  spread measured; a small decomposition through the built Dem Bones library).

*Not tested here, and why.* This shell has no Blender and no engine: `body.join_head`, `body.lod` (no meshoptimizer here
either), `body.bake_sim`'s simulation, `body.motions`' fitting of a library, `hands.gate` and `body.gate` run in
`phase4_test.bat`. No ComfyUI: the rigger comparison runs with `phase4_test.bat rig` (it asks before sending). The Windows
build of Dem Bones: `build_dembones.bat` (it needs Visual Studio's C++ tools or MinGW's g++).

*Waits on others.* The head's look (Phase 2's gate; the head asset is joined as it stands) and the hair (Phase 3): the
subject's body still wears the hair it was generated with, which the hair lane replaces.

*Added at the owner's word (03:48): the baked cloth's garment is a long cape worn by one of the forge's characters.* The
forge's worn file for that character holds the cape collapsed to 2 mm at the collar: it was made before a forge fix for
shrinking capes and never made again. So Polysmith hangs the cape itself: `body.wear` (the forge's `cloth_pin.py` with its
fixes, copied as `blender\body_wear.py`) puts the cape made on its stand onto the character's newest rigged body as a skinned mesh of
its own; `body.bake_sim` takes a garment that is its own mesh (`region: {"mesh": name}`, held at the shoulders where it
lies on the body) and its Blender step now collides the garment with everything but itself. `phase4_test.bat cloth` runs
it from `local\cloth_subject.json`. Checked here: the cape's own region and its pinned band are found (11,312 vertices,
900 held); plain skinning of the cape over the walk decomposes into 8 bones at 2.4 mm. The pose-interpolation refinement
stays off (the owner's word: off for now).

*From the owner's first full run (04:05, every check passed).* The engine's stills showed what the checks missed: the
levels of detail (`Body_LOD1..3`) were drawn on top of the full mesh, and the Blender route had merged each level's
parts into one material, so the hands' coarser copies wore the suit's and hair's texture as black and blue shards.
Fixed: each level keeps each part's material; the gate draws and counts the full mesh only; measures and later stages
read the full mesh only (a stage written after `body.lod` drops the levels and `body.lod` makes them again). The cape
hangs and swings, but 8 bones leave 36 mm on the walk and its folds came out as ragged strips: the cloth test now asks
for 16.

*Second run (05:03).* `body.lod` then stopped: Blender's level-of-detail step writes its levels without materials, so
each level's face now takes the material of the nearest face of the full mesh (checked on that run's own levels: the
hands keep 317, 217 and 172 faces at levels 1 to 3). 16 cloth bones bring the walk from 36 to 23 mm.

*Corrected on the way.*
- Section 5.4, B5: the pose-interpolation idea (PIS) was read from its abstract only; written so, it has a trivial answer
  (move the flesh onto a bone that does not turn) and did worse here. It is built, off by default, and its ledger entry
  stays unread: US 10,061,871 and US 9,928,663 claim weight optimisation by sampling skeletal poses (claims unread).
- Section 5.4, B6b: Dem Bones' own start (its clustering) left a real motion in rigid pieces its weight step never
  blended (42 mm); Polysmith gives it its own start (10.8 mm).
- Section 5.4, B5b: a helper's rule is only usable in a frame at its joint (in the model's frame a knee's helper moves
  tens of centimetres and its rule fails); and a static pose (the gate's) must set the helpers by their rules, or the gate
  judges a body without its correctives: both done.
- Section 3: the forge's sheet sets each column at its source's own width; for a body and its hands that made a 7,742 x
  2,048 sheet with the body stretched 2.8 times. Polysmith's skinned sheet is at most twice as wide as high.
- Section 2: no ComfyUI node pack is known for SkinTokens or Puppeteer; both come in by `body.rig route=file`. The forge's
  rigging request reads the body from ComfyUI's own input folder, so `route=comfy` needs the connection's folder.
- Shared files, not changed: `polysmith\geom\meshio.py`'s `Glb.add_view` copies the whole buffer each time it adds to it,
  so rewriting a person with 43 motions (some 13,000 pieces) never finished; `body\glbedit.py` gathers the bytes itself.
  `head\join.py`'s `head_weights` holds its own copy of the match-and-fill core, which `body\weights.py` now has in general
  form; it was left as it is (the head's file).

*Build F, blocks C and G1 (2026-12-12, on the processor).* `body.surface_measure` (facets of shading and shape, the
shoulders' slope) and `body.surface` (route auto: normals made again with a 60 degree crease, Taubin smoothing when the
shape is coarse; route remesh in Blender, written, not run). On `person_p4test`'s newest body: shading facets 0.0, the
shape's 47% fails, after `body.surface` 34.75% (passes, barely) and shading 1.3%; the shoulders pass (11.2 and 2.5) but
the stills show a funnel at the yoke: the outline's measure does not see it. *Continued:* a yoke measure that does
(0.89, limit 0.75) and `body.yoke`, which draws it toward a trapezius (0.64); not a piece cut from the second template. `body.gate` carries the surface numbers. The recipe now runs `skin.body` after the join, `body.surface` after
the levels and ends with `person.deliver` (the figure with the kit's skin extras; beside it the hair, `hair_place.json`,
the sway list and the performance): delivered on the processor from `person_p4test_4` (81 MB, eleven skin pictures,
the hair and the sung line beside it; that join is from before build F, so its hair placement is missing until
`body.join_head` runs again). `body.join_head` now records how it laid the head. *Not built:* G2's Person set as its own
engine set (the kit's test project draws full length, waist up, the face front, three-quarter, profile and close, each
state, the bare face and the performance on the delivered figure; the walk, the turn with the hair moving and the hand
beside the face are not drawn). *Not run:* Blender, the engine.

*Build R, block R3 (2026-12-12):* `body.mend` (worn pieces, the body's own hair left after the join, holes, the collar
laid on the body), `hands.paint`, the squat and sit grounded, the remesh route's names and hands, `body.start_picture`,
and the body lane's R0 numbers; the body does not yet pass its sets. Done note under "Build R" in section 12.

### Phase 5 · The object lane

Section 4: finishing first (O5 to O11, O13, O14), then generation (O2), then parts that move (`mark.parts`,
O12, O17 by marks), then clean colour and repaint (O15, O16) once a workflow for each has been tested and
its licence read. The learned models for joints and for UV charts are tried only if their licences read
clean.

**Done when:** section 4's mark, and RPG_Forge can ask Polysmith to finish a model it made.

**Done note, Phase 5 (2026-12-10).** Built in order as far as finishing, generation and parts that move; clean colour and
repaint (O15, O16) not started. "Done when" is not yet shown: it needs `things_test.bat` on the owner's computer, the
gate's looks, and a forge build (below).

*Built.* `polysmith\ops_things.py` and `polysmith\things_more.py` (loaded with every `ops_*.py`), with numpy modules in
`polysmith\geom\` (`surface.py`, `bake.py`, `lod.py`, `collision.py`, `mend.py`) and two Blender scripts (`retopo.py`,
`lod.py`). `docs\THINGS.md` is the stage page.
- Finishing: `mesh.mend` (the forge's mend and up proposal, copied), `mesh.retopo` (hero tiers; five remeshers tried,
  the best kept by surface distance and size), `mesh.uv` (xatlas on the welded surface, one chart group per marked part,
  texel density by tier, every map carried across exactly), `mesh.bake` (nearest surface; colour, metal, roughness,
  occlusion, emission, a normal map of the source's shape), `mesh.texture_up` (the forge's upscale graph on a ComfyUI;
  optional CC0 detail; `lanczos` resizes only), `mesh.lod` (meshoptimizer, else Blender's Decimate; each level's outline
  measured from six sides), `mesh.collision` (box, cylinder, capsule or sphere within the tier's tolerance of the convex
  hull, else CoACD hulls, a static mesh for building pieces; engine-named nodes and numbers).
- The gate: the Thing set now shows every level side by side and the collision over the model, and counts triangles per
  level (`gate_run.gd`; `gate.py` passes a stage's levels and collision).
- Hand-on: `asset.export` (one .glb with `<name>_LOD<n>` and collision nodes, `.prov.json` in the forge's form, an import
  preset and `polysmith_import.gd`, which gives each level its visibility range); `forge.take` (a forge model and its
  provenance, mapped to the ledger; nothing on the forge's side changed); `forge.finish` (a hand-off folder in the forge's
  form: take in and finish up to the gate, then hand passed models into `done\`); `forge.handoff` (one asset).
- `recipe.run` with `prop_finish` and `prop_hero`, stopping at the gate or the first refusal; `skip` leaves a step out.
- Generation: `generate.model` (TRELLIS.2 or Pixal3D through the shipped template, the proven 1024 preset unless
  `untested_ok`, sent only when the card lock is free and the queue is empty, out of memory never retried). No job has been
  sent: the owner's yes comes first, and this build's shell cannot reach a ComfyUI.
- Parts that move: `mark.parts` by painting (regions on the mark views, lifted and voted; overlaps to the part more views
  agree on; the rest is "body"); `mesh.split_part` (by part or plane, holes capped, pivot from a hinge mark, a point or
  the join, a `socket_<part>` node); `mesh.articulate` (hinge or slide, axis, range on the part's node and in
  `joints.json`).
- Ledger: `rpg_forge`, `realesrgan_x4plus` (read from a stored copy: read it again live), `upscale_model_other` (unread:
  any other upscale model blocks export until it has an entry), `polysmith_collision_fit`, `polysmith_texture_transfer`;
  meshoptimizer's Python wrapper noted; DirectPart's patent look recorded as a web search (no patent turned up; prior art
  from 2023 on). mark.parts by name, DirectPart's method, is not built.

*Tested here,* numpy only, on a copy of a real forge chair (15,000 triangles): `tests\test_phase5.py`, 5 pass (also under
pytest); Phases 0 and 1 still pass. New UVs: 206 pieces became 171 charts on one 1024 sheet, colour against the original
from two sides differing by 1.5 of 255 on average with the outline identical. Levels at 50% and 25%: outline 0.991 and
0.977 against the model at worst. A 1,500-triangle copy baked from the full model: 2.4 of 255 on average. Collision: the
chair needs 8 CoACD hulls at named tier (the best box is 68% bigger than its hull). Export with the gate's pass simulated
in that copy only: one .glb with three levels and the collision node, its provenance listing every tool's licence line;
a hand-off folder in the forge's form taken in and, after a simulated pass, handed into `done\`. Through
`python -m polysmith.ops` (the connector's own way in) the new operations answer.

*Not tested here, and why.* This build's shell is not the owner's computer: no Blender, engine or ComfyUI. 
`things_test.bat` runs a chair, a vehicle and a building piece the forge made through the connector (mend, tidy, measure,
uv, levels by Blender, collision, the gate with every level and the collision), and the chair again at the hero finish
(retopology, uv, bake), sending nothing to a ComfyUI. The looks and the export come after it.

*Fixed on the way.* numpy 2 refuses two-element vectors in `np.cross`, which the forge's up proposal used (fixed in
Polysmith's copy; the forge's own copy is not changed). A refused `forge.take` left a half-made asset; it now checks the
ledger first. The export counted level 0 twice. Shared file, not fixed here: `python -m polysmith.ops` runs ops.py as
`__main__`, so a module doing `from .ops import op` registers into a second copy that the connector never reads;
`ops_things.py` registers into both. The one-line fix in ops.py is in the session's report.

*Where it stopped.* After parts that move. Next, in order: the owner runs `things_test.bat`; the looks (`gate.result`);
`asset.export` of the three; the forge build that lets the forge hand models out (written in the session's report); a
first `generate.model` job when the owner says yes; then O15 and O16 once a workflow for each is tested and its licence
read.

*On the owner's computer, 20:43 to 21:00: `things_test.bat`, 14 of 16 checks passed.* Chair and vehicle (named tier):
mend, tidy, measure, uv, levels (Blender's Decimate), collision (8 hulls each) and the gate, all measurements passing;
looked at (turntable, the 1.8 m figure, moving light, every level, the collision): **both passed**, and both exported
(`work\thing_chair\out\`, `work\thing_vehicle\out\`: three levels and the hulls in one .glb, with provenance and
the import preset). The vehicle's windows are pale in every light (dirty glass painted into the colour): left for
`mesh.delight`, not a defect at named tier. The building piece stopped at measure: it leans 13.2 degrees as a whole.
The hero chair reached the gate and **failed the look**: a hole in the right rear upright, made by the retopology
(Quadriflow's result had 12 open and 8 non-manifold edges the tidied model did not have; its scoring measured surface
distance only). *Fixed:* a remesh that opens edges or adds pieces now loses, and if every one does, the model is kept as
it is; Quadriflow refusing quietly (it did after the voxel remesh) is now said; `mesh.straighten` (the forge's
Straighten) is new, and the recipe runs it by itself when a model leans as a whole; collision is fitted to the lowest
level (the vehicle's took 437 s at full size). 6 quick tests pass. Still to show: the piece and the hero chair again
(`things_test.bat piece hero`), and the generated chair (`gen_test.bat`).

*21:10 to 21:16: `things_test.bat piece hero`, all 5 checks passed.* The building piece was straightened by the recipe by
itself (13.2 degrees as a whole), then measured, levels, a static collision mesh and the gate: **passed** the look. The
hero chair: Quadriflow's broken result lost (12 open edges), Quadriflow on the voxel remesh now says it refused, and the
clean voxel-remesh-and-decimate result won (only 15% quads: edge-following quads need QRemeshify or QuadLoom installed in
Polysmith's own Blender); uv, bake, four levels, hulls, the gate: **passed** the look, the upright whole. Both exported.
So a found vehicle, a building piece and a forge chair (named and principal) have gone from take-in to a gate pass with no
hand edit, through the connector. Still open for "Done when": the *generated* chair (`gen_test.bat`, one ComfyUI job,
approved by the owner) and the forge side of the hand-off (a forge build).

*`gen_test.bat`, 20:12 to 20:21, all 3 checks passed.* One TRELLIS.2 job at 1024 on the art ComfyUI (approved by the
owner; sent with the card lock and queue free), 315 s; the model finished up to the gate by `prop_finish` and **passed**
the look; exported. **Section 4's mark is met**: a generated chair, a found vehicle and a building piece each went from
take-in to a gate pass at their tier with no hand edit, from the connector alone, and the hero finish passed too. Phase 5's
"Done when" now waits only on its second half, RPG_Forge asking Polysmith to finish a model, which needs the forge build
written in the session's report (the forge's hand-off door carries pictures only). Not started: O15, O16.

*Built after, at the owner's word (21:21): the rest of Phase 5.*
- *The ops.py fix* (a shared file, at the owner's word): under `python -m polysmith.ops` the module now registers itself as
  `polysmith.ops`, so every `ops_*.py` registers where the connector looks. Checked in isolation.
- *The forge's door for models* (the forge changed, at the owner's word): `forge/handoff.py` gains
  `handoff out-models <game> <try ids>` (each try's model as made with its .prov.json, and handoff.json with kind, real
  size and tier) and, in `handoff in`, filing each returned model as a new try beside its parent, waiting in Review with the
  forge's geometry checks and the tool's licence key; `handoff_models_out.bat`; `tests/test_handoff_models.py` (2 pass in
  a copy). Polysmith's side maps the forge's kinds (building to piece; a body is refused) and names each asset after its
  hand-off. `forge_door_test.bat` runs the door both ways.
- *Quad retopology:* `retopo_install.bat` (`polysmith/addons.py`) downloads QRemeshify's latest release, checks the licence
  in its manifest, and installs it into Polysmith's own Blender with Blender's own extension command; `retopo.py` runs it
  first (its operator is `qremeshify.remesh`; it makes a new object, has no face target, so its scale is adjusted once).
  Its stage records `qremeshify` and `quadwild_bimdf`.
- *O15 and O16* (`polysmith/things_colour.py`, `geom/views.py`, `comfy/flux2_graph.py`): on the `picture.edit` ability,
  not the `picture.delight` / `texture.repaint` the plan names (correction): neither has nodes on the art ComfyUI, and
  installing them would change a ComfyUI Polysmith does not own. The colour is drawn from six sides with no light on a
  chroma-green ground, each view is edited by FLUX.2 [klein] 4B (one job a view, only when the card is free), and the views
  are baked back blended by facing; a view whose outline moved or no longer matches is refused. Tested here: views drawn
  and baked back unedited change the colour by 0.41 of 255; a shifted view is refused; a warm tint lands on 71% of the
  texels (the rest are not seen from outside). Ledger: `qwen3_4b`, `flux2_vae` (Apache-2.0; the VAE's line read through
  reports of the maker's announcement: read again at the source), `polysmith_view_bake`. 7 quick tests pass.
- *To run:* `retopo_install.bat`, then `things_test.bat hero`; `colour_test.bat` (12 small edit jobs); 
  `forge_door_test.bat`, a look, then `forge_door_test.bat in`.
- *21:36 to 22:01:* `retopo_install.bat` installed QRemeshify 1.1.0 into Polysmith's Blender. `things_test.bat hero` passed
  twice, but QRemeshify did not run ("No selected objects": with no window, the add-on reads a selection the background
  run does not give it), so the clean voxel route won again. *Fixed:* it is now handed the object, the view layer and the
  collection directly (`temp_override`). To show: `things_test.bat hero` once more.
- *23:12 to 23:59, the last runs:* `colour_test.bat`: clean colour (O15) passed (five of six views used; the side view
  refused at an outline match of 0.85; a faint green cast on the seat top noted for later). Repaint (O16) first returned the
  reference picture itself for every view (an edit started from blank noise); the outline check refused all six, nothing
  was baked. *Fixed:* repaint now starts from each view and redraws 0.8 of it (`denoise`, `SplitSigmasDenoise`); it then
  passed (front, back, top and three-quarter used; the side views, a few thin lines, refused). Also fixed: the connector's
  wait failed on a done colour job (its views carried no picture), and the tests now stop on a failed wait instead of
  asking again; the `.bat` files made in this phase are CRLF. `forge_door_test.bat`: a forge try came in through the door,
  went through `prop_finish` to the gate, passed the look, and `forge_door_test.bat in` handed it back; the forge filed it
  as a new try waiting in Review, with its checks and the tool's licence key. **Phase 5's Done-when is met.**
- *00:02 to 00:12:* `things_test.bat hero` passed, and QRemeshify ran in it: all quads and the closest to the source of every
  candidate (95% of points within 0.07% of the model's size), but it left 12 faces collapsed to no area and overshot the
  faces asked (26,072 for 15,000), so the scorer rightly chose the voxel route. *Fixed:* collapsed faces are welded and
  dropped after it (checked on its saved result: none left, no holes), and its scale is aimed as 1/faces (as measured).
- *00:24 to 00:36:* `things_test.bat hero` passed again; QRemeshify hit the faces asked (17,126 for 15,000) and its collapsed
  faces were gone, but two small flaps (faces glued back to back on the same corners) left 3 bad edges, so the voxel route
  won once more. *Fixed:* every copy of a repeated face now goes, not all but one (checked on its saved result: no bad
  edges, no holes). To show: `things_test.bat hero` once more.

### Phase 6 · Performance

Section 7 in this order: speech and singing to visemes, face from a camera, fingers from a camera, body
from a camera, then the optional pieces.

**Done when:** a sung line and a spoken line each drive a head made in Phase 2 in the game engine.

*Build F, block D (2026-12-12, on the processor).* `perform.sing`, `perform.speak`, `perform.eyes`, `perform.face`,
`perform.fingers`, `perform.body` and `perform.gate` (`polysmith\perform\`, `polysmith\ops_perform.py`,
`gate\gate_perform.gd`, `docs\PERFORM.md`). On the first subject's head: a made line of 12 words over 10.1 s drives 28
shapes on Head, Teeth and Tongue and the eye nodes, every measure clean (`77_perform_sing`). `tests\test_phase6.py`
passes (6). Phonemes by rules: the pronouncing dictionary's ledger entry is `unread`, so it is not used. Patent look
recorded for lip sync and living eyes. *Not run:* the engine (stills and film), MediaPipe's film paths. *Not written:*
D5's fitting of a body's rotations onto the shared layout.

### Phase 7 · The window finished, and release

Every section of section 10; the Hair lab's drawn marks; colour by how made; a README that takes a stranger
from nothing to a first model; the Mac notes; the third-party notices file.

For people who are not us: the Connect page finished; bring-your-own-workflow with a worked example;
`rig_install.bat`; the Comfy Cloud connection tried for real; the smaller memory presets run by someone
with a smaller card and their marks recorded; a page for each way in (a picture and a ComfyUI, a model and
no ComfyUI, their own workflow).

**Done when:** on a computer that has never seen RPG_Forge, with a stock ComfyUI on its default address,
a person goes from a download to a gate-passed prop by following the README; and on a computer with no
ComfyUI at all, a model from elsewhere is finished and passes the gate.

**Done note, Phase 7 (2026-12-11).** Built while `test_all.bat` ran, so only in `polysmith\web\`, `docs\`, `README.md` and
new files; the few edits that touch files the run loads wait for it (below). **"Done when" is not met yet:** it needs a
computer that has never seen RPG_Forge, which only the owner can arrange.

*Built.*
- *The window, every section of section 10* (`polysmith\web\`): Home, Connect, Assets, People (Head, Hair, Hands, Body,
  Motions as tabs), Things, the Hair lab, Gate, Runs, Licences, Notes, Settings, and two more: Operations (every operation
  with a form made from its own input description, the list an assistant gets) and Guide (the README and the pages, as
  written). It has no logic of its own: every page shows what an operation returns and every button calls one, through
  the same `ops.handle` the connector uses. The pages for Phases 2 to 4 are built to what the operations return, not to
  today's pictures: a stage shows its whole result and every picture it wrote, whatever they are. No page for Phase 6.
- *The 3D view* (three.js, already in the repository): textured, clay, wire, normals and **how made**; a slider for every
  shape; the bone list with each bone's weights; the model's own motions played; a level-of-detail switch (named
  `_LOD` nodes or a stage's `lods\`); the collision drawn over the model.
- *Colour by how made*: `asset.made` reads each mesh's origin from the asset's own history. The colours are section 10's
  six (generated, template, library, baked, hand-edited, script) and two more the history needed: *made by rule*
  (Polysmith's own code from measured rules: hair cards, correctives) and *brought in* (a model from elsewhere, as it
  came; it is not claimed to be generated when nothing says so).
- *The Hair lab's marks drawn by hand* (`static\markpad.js`): the seven mark views from `hair.mark`; a parting as a line,
  tie, braid, hair and not-hair as regions, each new region the next free name; drag a corner to move it, Shift-drag to
  move the whole mark; saved with `hair.mark` and lifted at once, a moved mark taken off first with `mark.clear` (kept
  aside) and given again with its other views on the same pictures.
- *Connect, finished*: this computer (Blender, the engine, the Python packages, templates, the gate project, card locks,
  what is switched off) by `programs.check`; every ComfyUI with each ability ready, nearly or not here and the exact fix,
  where each ability goes and what is off without one (`comfy.check`); the model files and where they are published;
  add, change or take out a connection (`comfy.connect`, a copy of the settings kept first); one small test model
  (`comfy.test`: a stool Polysmith draws itself, through `generate.model`, a test-only asset).
- *Bring your own workflow* (`polysmith\comfy\byow.py`): an API-format workflow, its nodes found by `POLYSMITH_` titles
  (a title may name its field after a colon), the editor format refused with the fix, copied to `local\workflows\`, its
  model files listed, packs known to carry the two research-only NVIDIA libraries named, checked against a running
  ComfyUI's own node and model lists (nothing sent), entered unread until its owner says what is in it
  (`comfy.workflow_add`, `_check`, `_say`, `_list`). Page `docs\WORKFLOWS.md` with a worked example and a four-node example
  file, `workflows\_examples\upscale_your_own_api.json`.
- *`rig_install.bat`* (`tools\rig_install.py`): a second ComfyUI for rigging (ComfyUI v0.44.0, its own PyTorch,
  ComfyUI-UniRig at the commit that was read) in one folder, `local\rig\ComfyUI` or `--to` any folder off the system drive
  and the profile; it says the download's size and asks first; it carries the four fixes the forge's installer learned
  (the pack's environment pinned to Python 3.11; an environment built for another Python moved aside and built fresh;
  every cache and the pixi program kept in the folder; the node scan's whole error shown); a free port from 8189, not a
  fixed one; `rig_start.bat` left in its folder; the connection added to the settings only on Y. `--dry-run` says every
  step and changes nothing (tried here).
- *The README* (added to, not replaced): the three ways in, the window, Connect, `rig_install.bat`. A page for each way
  in: `docs\START_PICTURE.md`, `docs\START_MODEL.md`, `docs\WORKFLOWS.md`. `docs\WINDOW.md`, `docs\MAC.md` (marked untried
  on a Mac throughout) and `THIRD_PARTY_NOTICES.md` (what is in the repository, what the .bat files fetch, what
  `install.bat` and `rig_install.bat` install, what people install themselves).
- *The sweep* (`tools\sweep.py`): the repository's own check (`commit_check.problems`, with `local\commit_words.txt`) on
  every file git would push, plus paths on a computer, user folders, private network addresses, and the distinctive
  parts of the paths in `local\*.json` (words found in more than six files are ordinary English and left out). Run on
  every file: two Done notes named one game's character and a game's light preset, and one pointed at a forge build;
  made neutral. What is left: ordinary words (wall, cape, stool), `tests\test_phase0.py`'s commit-check fixture (an
  attribution line on purpose), and one sample path in `tests\test_phase1.py` (below).
- New operations, in `polysmith\web\ops_window.py`: `asset.stage`, `asset.made`, `asset.cards`, `mark.get`, `gate.runs`,
  `licence.uses`, `notes.list`, `settings.get`, `settings.set` (the settings a person may change from the window; a
  copy kept in `local\settings_history\`), `programs.check`, `comfy.find`, `comfy.connect`, `comfy.models`, `comfy.test`,
  and the four `comfy.workflow_*`.

*Tested here,* on a copy of real assets (things, a head on its body, hair) with the window served and driven in a
browser: every section draws; the 3D view in each shading, how made, a shape slider, a bone's weights, the motions,
the levels and collision; a parting and a not-hair region drawn, one moved, saved and lifted (`parting.lift.json`,
`not_hair.lift.json`); a look given with a defect placed by clicking a still; a measure from an asset's page; Connect
against a stand-in ComfyUI (ready, nearly with the fix, not here); bring-your-own on the example file, the editor format
refused, a missing title refused, a pack with an NVIDIA library marked not commercial-OK, contents said and the state
become ok. On the owner's computer, read only: the new operations answer on the real work folder, and phase 1's
window test's checks (the page, three.js, status, a refused file outside work) pass with the new server.

*Not tested, and why.* No Windows run of the window yet (`polysmith.bat`); the rigging install for real (long downloads:
`rig_install.bat`). **Not mine to do**, listed for the owner: the Comfy Cloud connection tried for real (Connect takes its
address, key and `/api` prefix; nobody has sent it a job); the smaller-memory presets run on a smaller card and their
marks recorded; the whole of "Done when" on a computer that has never seen RPG_Forge.

*Waits for the test run to finish* (each written out in `local\tmp\phase7\AFTER_THE_RUN.md`):
1. `polysmith\ops_window.py`, two lines, so the connector and the command line load the window's operations too (until
   then only the window has them).
2. `generate.model` uses a brought workflow when one is in use (`things_more.py`, a few lines); until then the brought
   workflow is checked and recorded but not sent.
3. `licences.check` reads a brought workflow's state for its `workflow:<ability>:<name>` key.
4. Three ledger entries for what `rig_install.bat` installs, read at their sources today: PyTorch (BSD-3-Clause),
   comfy-env (MIT; read through a stored copy, to read again live), pixi (BSD-3-Clause).
5. `tests\test_phase1.py`'s sample path made neutral.

*Corrected on the way.*
- Section 10: two more colours (*made by rule*, *brought in*), above. Settings shows the tiers' budgets as the code holds
  them; changing them from the window would change nothing the code reads, so they are shown, not edited.
- Section 8: the operations above join the list.
- A read operation writes a run folder each time it is called, so a window that polls would fill `logs\runs\`: the job
  tray reads the queue directly and the counts are asked when the page changes, not on a timer.

*Build P, block P0 (2026-12-13).* The five edits that waited are in: the connector and the command line load the window's
operations, `generate.model` sends a brought workflow in use, `licences.check` reads its state, the three ledger
entries are entered (one read again at its source), the test's sample path is neutral; the sweep prints no finding.
Note: `docs\BUILD_PASS.md`.

### Phase 8 · Skin

A lane of its own (operations `skin.*` in `polysmith\ops_skin.py`, code in `polysmith\skin\`, page `docs\SKIN.md`, gate set
`gate\skin_sets\skin.json`). It takes over `head.delight`, the colour half of `head.bake`, and `head.skin_detail`, which
stay as they are until each piece here passes the gate and are then called from here. It runs after build 2b and needs
the repaint built for things (O16). Five builds, each a session, in this order; 8a is the one that shows at once.

**Why** (first subject, sheet `stages\46_head_skin_detail\head_base.png`, run `20261211-133902_head`): 21% of the colour
sheet comes from the portrait, the rest is a blurred fill that steps in bands; the portrait's shine and nose shadow are
in the colour; its lashes and liner are painted on the lids; its camera is 17 pixels off; the pore relief is all but
flat at this sheet size; the gate loads `Skin` as a plain material with no subsurface scattering; the body's skin, cloth
and leather share one roughness; nothing about skin is measured.

**What skin is made of here.** Layers, each its own picture or rule, put together at export, so any one can be changed
without redoing the rest:

| Layer | Holds | Made from |
|---|---|---|
| base | real skin texture everywhere, toned to the person | a CC0 skin sheet carried onto each template's layout once |
| identity | the face as the portrait shows it, light taken out | the portrait, pinned to the head; the sides repainted from it |
| pigment | the colour split into melanin and blood, per texel | by rule from the two layers above (published skin-colour models) |
| features | moles, freckles, scars, a tattoo, stubble | found in the portrait or placed by marks; kept apart from the skin |
| make-up | lips, shadow, liner, blush | what the portrait wears, measured as a layer over the skin |
| relief | folds and lines; pores; wrinkles that come with expressions | the target (large), a tiling detail layer (pores), by rule from each shape (wrinkles) |
| shading | roughness, how much light passes through, occlusion in folds | by rule from region, thickness and curvature |
| states | flush, pallor, sweat, tears, grime, a bruise, sun | region masks and strengths a game turns up and down |

**Build 8a · Foundations: the source, the base, the light.**
- **K1, read first.** Ledger entries and licence reads, with the patent look the plan asks of methods written here.
  Nothing is used before its entry says so; where code cannot be used the idea is written here. Found 2026-12-11 by a
  web search (pages read, not the repositories' files: each needs its own read):

  | What | Gives | Stated | For |
  |---|---|---|---|
  | OpenDelight (SIGGRAPH 2026, arXiv 2605.05636, github.com/yxuhan/OpenDelight) | a network that takes the light off facial skin; its authors show it against the best closed model | code GPL-3.0 (the repository's LICENSE); a trained model named in its README, where it is kept and under what terms unread; needs PyTorch, so it runs in a ComfyUI or beside Polysmith, never inside its environment | K4: the first route to try for the face, ahead of Marigold |
  | Marigold appearance and lighting models | base colour and shading from any picture | in the ledger, with conditions | K4, for skin that is not a face |
  | The two MIT skin shader sets in the ledger | subsurface skin, make-up, a wrinkle system, eye wetness | MIT | K7, K14, K16 |
  | The library's CC0 skins; a CC0 tiling pore material | the base layer; the pore tile | CC0 as listed where they are kept | K5, K13 |
  | Facial Microscopic Structures Synthesis from a Single Unconstrained Image (SIGGRAPH 2025) | pores and fine wrinkles as a model with a few meaningful numbers, fitted to a patch of the picture's skin in seconds | paper; no code found | K13: written here, fitted to the portrait's own skin |
  | Domain-Tuned Diffusion Super-Resolution for 4K Facial Asset Maps (arXiv 2611.21890) | 1K face maps to 4K by small adapters on a picture model, tiles held in place | paper; no code found | section 13's 4K track: the recipe, once there are maps to tune on |
  | S3-Face (CVPR 2025); skin colour as melanin and blood (Tsumura 2003, Jimenez 2010) | the split K8 makes, as others make it | papers; S3-Face's code unread | K8: written here |
  | FreeUV (CVPR 2025); Relightify (2023) | the unseen part of a face's sheet filled by a picture model working in the sheet itself | papers; code and the head models they rest on unread | K9: the idea, on the edit ability Polysmith has |
  | A Lightweight Differentiable Method for Real-Time Skin Rendering (arXiv 2611.14451) | the scattering numbers a game's skin shader wants | paper | K16: reference |
  | UVAPM (github.com/MVIC-DAI/UVAPM) | a face's colour sheet from one picture | MIT stated; rests on several other models, each unread | reference only |
  | Wrinkle maps blended by shape (Jimenez and others 2011, and after) | K14's method | papers | K14: written here |

  **A patent to record before K13 and K14:** US 12,367,635, "Skin microstructure texture filtering for runtime facial
  animations", describes tiled microstructure normal maps for regions of a face blended by masks and changed as the skin
  deforms. Claims unread. Recorded, not judged. **The owner decided 2026-12-11: K13 and K14 are built as planned;** the
  ledger entry records the patent and that decision, and the build does not wait on it.
- **K2, the start picture** (`START_PICTURE.md`): flat, soft, frontal light, matte skin, hair off the face and neck, eyes
  open, mouth shut. `skin.source` measures a portrait against that (shine, shadow, how much skin shows) and says.
- **K3, pinned.** After the camera fit the portrait is warped so each landmark lies on its own point of the head; the
  residual said before and after (under 3 pixels to start).
- **K4, the light out** (`skin.delight`): the broad light as now; then highlights (bright and pale against the skin round
  them) and hard shadow edges found and filled from the skin beside them. Route `model`: OpenDelight on the face where
  K1's read allows (through a ComfyUI or its own small runner), Marigold elsewhere; the rule stays as the route with no
  model, and the gate's shine-left number says which did better on the subject.
- **K5, the base** (`skin.base`): the CC0 sheet on the template's layout, toned to the person; the portrait laid over it
  with a wide soft edge; no blur-fill anywhere. Neck, ears, scalp under the hair and the back of the head are base skin.
- **K6, one tone.** The person's tone measured once (melanin and blood, K8's split, or plain colour until then) and used
  by head, neck, hands and bare body skin.
- **K7, the gate shades skin as skin.** Subsurface scattering in skin mode with a strength picture, light through thin
  parts, the roughness picture, occlusion; all in `materials_loaded`. The Skin set: cheek, forehead, nose and ear close,
  the ear lit from behind, the neck's join, a hand beside the face, a light swept round; the portrait beside each still.
  Measured: share of real texture against blur; banding along lines across cheek and neck; shine left in the colour;
  tone difference between face, neck and hands; the likeness mark unchanged.
- **Done when:** the first subject's close-ups show no bands, no painted shine, a soft shadow edge, one skin from face
  to neck, and the numbers are in the run.

**Done note, build 8a (2026-12-11).** Built and checked on the first subject in numpy and Polysmith's own renderer
(quick tests only); **the engine has not run the Skin set** (`gate\gate_skin.gd` is written on the Head set's script and
has not been through Godot). "Done when" is met by the numbers, which are in the run (`skin.json` in the `skin.base`
stage, with the same numbers for the colour head.bake made); the close-ups wait for `skin_steps.bat` on this computer.
The lane runs on its own asset (`skin.new`: the head asset is only read), so it never touched the head's files;
head.delight, head.bake and head.skin_detail are unchanged.

First subject, `head_subject1_skin_2` (from `head_subject1`'s newest head), against head.bake's colour:

| | head.bake | skin.base |
|---|---|---|
| real texture (share of the skin from a picture of skin, not a fill) | 0.21 | 1.0 |
| bands per 100 texels on lines across cheekbones, cheeks, neck | 0.49 to 2.21 | 0 to 0.25 |
| shine left (the portrait's skin) | 0.083 | 0.032 |
| face to neck (CIE76) | 4.85 | 0.83 |
| the portrait against the head's points (mean) | 12.9 px | 1.7 px |

*K1:* ledger entries and licence reads in `polysmith\licences.json` and section 12 of the research ledger. OpenDelight's
code is GPL-3.0 (use). **Its trained model is kept on Google Drive (a link in `doc/TEST.md`) and states no licence
there or in the README;** it was trained on FaceOLAT (stated "academic research purposes only") and the authors'
private scans. Its entry is `unread`, so an asset that used it cannot be exported. What its inference loads: the ibug
face detector and landmarker (no licence stated; one page not read, the fetch service's limit), facer's parser (code
MIT, weights unstated), DAViD's matting model (MIT); MAE (CC-BY-NC) is named for download but test.py does not load
it. No CC0 pore tile was found (K13 falls back to the rule). US 12,367,635 is recorded with the owner's decision. The
methods written here have their patent looks in their entries.
*K2* (`skin.source`): the subject misses on shine (0.098 of its skin), light from one side (its brighter cheek 2.1
times the other in linear light), broad light, hair over the face (0.097 of the oval) and level (3.02 degrees against
3); it passes skin showing, eyes open, mouth shut and square. *K4* (`skin.delight`): shine 0.072 to 0.036 and cast shadow 0.010 to 0.004 of
the skin on the portrait; five shadows lifted (gains about 1.2 to 1.4). Route `model` runs a command named in
`local\settings.json`; with the model unread it is for test-only assets. *K3* (`skin.pin`): 296 points used (14 left
out for disagreeing with their neighbours: landmarks on the wrong vertex), residual 12.9 px mean before, 1.7 after
(p95 4.5), the map's smallest stretch 0.22. *K6* (`skin.tone`): measured once on the delit portrait's lit face skin.
*K5* (`skin.base`): MakeHuman's `young_caucasian_female` (CC0) carried onto ICT's layout once (4.6 million texels, 18
mm p95 from MakeHuman's surface, mostly the neck's lower edge and the ears); the portrait over it on about 10% of the
sheet (the face's lit skin; the neck, ears, scalp and back are base). *K7*: scatter, thin and occlusion pictures beside
the colour; `skin.gate` gives the `Skin` material skin-mode scattering, transmittance and occlusion and lists them in
`materials_loaded`; the Skin set's stills and measures as in `docs\SKIN.md`.

*Corrected on the way.*
- The shadow step first lifted any skin 20% under the broad light: it took the face's own form shading and painted
  flat orange patches on both sides of the face and the neck. A shadow is now a region whose edge is a sharp step
  (the step just across it most of the step further out), lifted by the skin just across its edge, at most 1.6.
- The portrait was laid on the neck too (its under-chin shadow and collarbones came out as a grey patch): the plan
  says the neck is base skin. The portrait is now held to the face oval (grown 2%), and to skin lit like the tone
  (hair's shade at the face's side took a grey band).
- The base was toned against its own whole-sheet median: its scalp is darker than its face, so the face came out
  lighter than the portrait. It is now moved onto the portrait's own skin where the portrait lies on the head.
- Choosing the base sheet by colour alone chose an old face's skin (its wrinkles came with it): the sheet is chosen
  within the asset's age (`young` unless set).
- MakeHuman painted broad shading into its skins (muscle down the neck, an orange stubble scalp): the base now keeps
  only what is finer than 1/60 of the sheet's height (about 4 mm on the face).
- Pinning folded with all points in (two landmarks on one vertex; points on the wrong vertex): duplicates merged,
  points that disagree with their neighbours left out, the spline smoothed only as far as it must.
- The bands measure first counted the portrait's own pores; a band is now a step the same way in the same place on
  four of seven parallel lines, on lines kept off the nose, lids and lips.
- The light through thin parts first spread over the upper lip (from the nose's soft mask): now the nostrils only.

*Not tested:* the engine (every still, the skin-mode material, transmittance, the likeness against the mark on the
engine's front still); route `model` (no model may be fetched for it yet); `skin.new` on MakeHuman's head. *Known:* the
middle of the face is the portrait's own colour, warmer and darker (its contour make-up) than the even base round it
(8b: K9, K10); MakeHuman's ears are shaped unlike ICT's, so the base on the ears comes in patches; the first subject's
hands are lighter than its face by about 12 (CIE76) and are said, not failed (8e); the joined figure carries the head's
colour as it was when joined, so the gate lays the new colour on its `Skin` material until `head.join` runs again.
New: `skin_steps.bat`, `tests\test_phase8.py` (in `test_all.bat`, with a `skin` step after the heads).

*First engine run (owner's, 2026-12-11, gate run `20261211-152706_skin`):* measurements pass (no fails), the likeness
0.039 against the head's mark 0.05, `Skin` drawn with skin-mode scattering, transmittance and occlusion (all in
`materials_loaded`). Looked at, three faults, fixed after it: lit skin clipped to white under `neutral_studio` (the
head's old colour did the same), so the set now has its own softer preset (`gate\lights\skin_soft.json`, AgX); the
ear lit from behind glowed in stepped red layers (transmittance depth was 8 cm in a head file at 2.25 times real
size, with a boost): now 1.5 cm real, scaled to the file, no boost; a thin bright line along the seam between the
face's and the back of the head's islands (the scatter picture was 0 off the islands in the smaller mipmaps): the
shading pictures now fill every empty texel from its nearest island. Still seen, not fixed here: the face reads pale
and flat beside the portrait (no make-up, base around the middle of the face: 8b); the join to the collar is the
yoke's (build 2b).
*Second engine run (`20261211-153950_skin`, under `skin_soft`):* measures pass, likeness 0.039; lit skin no longer
clips. Still seen and fixed after it: the seam line stayed (the colour sheet, like head.bake's, was black beyond an
8-texel bleed, inside reach of the smaller mipmaps): every off-island texel now takes its nearest island's colour; the
ear lit from behind still glowed in steps (the transmittance reads the shadow map, whose texels were coarse for a head
file 2.25 times real size): the set's shadows now reach 2 m, not 4, for twice the resolution. Fixed in `skin_steps.bat`:
it took the newest skin asset by its record's clock, which differs between this computer and the build machine; it
now takes the highest number.

**Build 8b · Colour.**
- **K8, pigment** (`skin.pigment`): each texel's colour split into melanin and blood by rule; the tone, a tan, a flush
  or pallor are then changes of two numbers, and rule-made colours scale with the person's own tone.
- **K9, the sides** (`skin.sides`): three-quarter and profile views repainted from the portrait as reference and baked
  back by facing; a view that changes the face's shape is refused. Second route, tried beside it: the sheet itself
  handed to the edit ability with the seen face and the base skin in place and only the unseen part to fill.
- **K10, colour by region:** warmer cheeks, nose, ears and knuckles, cooler jaw and under-eye, as blood not paint,
  light-handed, under the portrait's own colour where the portrait sees.
- **K11, make-up and lashes** (`skin.makeup`): the lid margin takes skin and shadow colour only (lashes are cards);
  lips, shadow, liner and blush lifted off as a layer with its own roughness; `none` gives the bare face.
- **K12, features** (`skin.features`): moles, freckles and scars found in the portrait kept sharp through every step;
  others placed by marks; stubble as its own layer.
- **Done when:** the bare face and the made-up face both pass the Skin set from one bake, and the sides carry skin
  detail at the profile.

**Build 8c · Relief and shading pictures.**
- **K13, three sizes of relief:** large (folds, lines) from the target as now; pores as a small tiling normal with a
  region mask (finer on the forehead, coarser on the nose and cheeks) exported as the engine's detail layer; the sheet
  keeps only what it can hold. The pores' size, spacing and direction per region fitted to a patch of the portrait's
  own skin where it is sharp enough (after the 2025 paper in K1), else the rule's defaults.
- **K14, wrinkles that move** (`skin.wrinkles`): for each expression shape, where the surface is squeezed and which way
  (from the shape itself); lines laid across the squeeze as normal detail, grouped into a few shared sets (brows up,
  brows down, squint, smile, nose, lips), each driven by its shapes' weights in the engine.
- **K15, shading by rule:** thickness (a ray inward) for how much light passes through ears, nostrils and lids;
  occlusion in folds; roughness from region, pores and oil (forehead, nose); lips and the lid's wet line their own.
- **Done when:** brows up shows forehead lines and a smile shows its fold in the gate's stills with the plain shapes
  beside them, and a close-up at 1080p shows pores under a raking light.

**Build 8d · The engine side and states.**
- **K16, the kit** (`polysmith\export_kits\`): a skin shader started from the MIT sets (detail layer, wrinkle sets by
  shape weight, pigment controls, wetness), with a plain-material preset for lower tiers and other engines; the .glb
  stays ordinary PBR, the extra pictures and what drives them written in its extras and in section 9.2.
- **K17, states** (`skin.states`): flush, pallor, sweat, tears (a wet path from the eye), grime, a bruise, sun; each a
  region mask and a strength, shown as a row in the gate.
- **K18, the wet edge of the eye:** the lacrimal line and the eye blend left out of the head so far, with the kit's
  shader.
- **Done when:** a game project with only the kit and the .glb shows the same stills as the gate, and every state can
  be turned by one number.

**Build 8e · The whole person, every tone, the tiers.**
- **K19, the body:** bare body skin on the same layers (base, tone, pigment, relief); cloth and leather their own
  roughness (build 4b's T5 moves here); nails; the joins head to neck, neck to body, wrist to hand measured in colour,
  relief and roughness.
- **K20, every tone, every age:** three more subjects through the lane before it is called done: a dark skin, an older
  face, a bearded face. No rule may assume a light skin (shine, blood colour, how much light passes all follow K8).
- **K21, tiers:** crowd: base and tone only, one small sheet; named: base, identity, roughness; principal: all but
  K14 at the gameplay level, all at the close-up level; film: all, larger sheets. Channels packed; memory said.
- **K22, skin that is not human** (a profile per asset, as proportions have): `human` the default; `synthetic` (seams,
  an even sheen, no pores or blood); `as_made` (measured, never changed).
- **Done when:** one principal person passes the Skin set at both levels with head, neck, hands and body as one skin,
  and the three further subjects pass with no rule changed for them.

*Build F, block B (2026-12-12, on the processor).* `skin.layers`, `skin.relief`, `skin.states`, `skin.pack`,
`skin.profile`, `skin.body` (`polysmith\skin\layers.py`, `relief.py`, `body_skin.py`; the operations in
`polysmith\ops_skin_layers.py`, beside `ops_skin.py` rather than in it, so the two lanes' files are not edited at once).
On a skin asset from the first subject's new head: the base passes (real texture 1.0, bands at most 0.245, shine 0.032,
face to neck 1.79 apart); make-up 3.2% of the skin, features about 1%; pores at the rule's 0.35 mm (the portrait's own
spacing read from the delit portrait from now on); wrinkle sets, thickness (ears' 10th percentile 5 mm), states; packed
for the principal tier into the head's file with eleven pictures (203 MB uncompressed; the budget raised to 256 MB by
the owner's ruling). `skin.gate` now draws a packed head with the engine kit. `tests\test_buildf_skin.py` passes (8).
*Not run:* the Skin set in the engine with the kit. *Not built:* K9's sides (it needs the picture model on the card); K20's three other subjects are open. *Continued:*
K18's lacrimal line and eye blend are in the head's file with materials of their own.

*Build R, block R2 (2026-12-13).* The layered pack's black was the kit skin shader's transmittance depth (zero where the
thin picture is 0; the engine divides by it under lights without shadows): fixed in the shader. The Skin set draws under
`kit`; eye make-up is measured in the portrait and laid with the head's lids (K11), the lips take the portrait's colour,
the lids' patches are carried in; the rule's roughness is drawn; skin.body moves the shade too (no white texels); the
pack is weighed on the card (108.7 MB of 256). Still open: the ear's red lines (R2.4), face to hand under one light, the
made-up head's likeness (mostly the head's). Full note under Build R.

*Build P, block P0 (2026-12-13).* The kit's skin shader computes the light through thin skin itself (the ear's red
lines: 0.76% to 0.36%, limit 0.5%), and a head's or a person's pictures are written compressed for the card beside
the plain ones by the engine's own encoder (a packed head: 112.7 MB on the card from the real files, 482.7 plain).
Note: `docs\BUILD_PASS.md`.

- After P0 (2026-12-13): the teeth's rows placed by the lips' line and the shut-lip viseme mended (`head.shapes`); the Head set's unlit still drawn from the portrait's own camera distance; the join's yoke a line carried on from the shoulders. Nose to lip and the collar's number still fail: see the note at the foot of `BUILD_PASS.md`.

### Review builds (2026-12-11): proportion, hair likeness, the body at take-in, the gate

Cut from a review of the runs so far. Each is a build of its own, in section 15's form, and belongs to the phase it
names. They can run side by side: 2b touches the head's files, 3b the hair's, 4b the body's; G is small and goes with
whichever build reaches the gate first.

#### Build 2b · Proportion: the head on its body

**Why.** Run `20261211-133902_head`, first subject, measured from the joined file: the body's own height without its
hair 1.719 m, its shoulder tops 1.385 m, its own chin about 1.53 m, its Neck joint 1.423 m and Head joint 1.544 m. The
new head: chin 1.524 m, crown 1.751 m, 22.7 cm tall. Chin above the shoulder tops: 13.9 cm, where a person of that height
has about 9 cm (5 to 6% of stature). The join's two anchors both come from the body's own head: "chin on the body's
chin", and the limit of 10 cm over the Neck joint, which on a skeleton made from a chin marker is the same height again
(1.524 m against 1.53 m: the limit moved the head 6 mm). A generated body's own head is often small and its neck long
(here about 8.7 heads tall), so a true-size head set on that chin grows upward: the figure gained 3 cm and the neck kept
its length. The gate's `measurement_fails` was empty: nothing measures a figure's proportions.

**Needs:** Phase 2's chain as it stands; the first subject and its body.
**Folders:** `polysmith\head\join.py`, `blender\head_join.py`, `polysmith\head\gate_head.py`, `polysmith\head\export.py`,
`polysmith\head\shapes.py`, `polysmith\gate.py`, `gate\head_sets\head.json`, a new `polysmith\body\proportions.py`,
`docs\HEAD.md`, `docs\GATE.md`.
**Read:** this build; the join's row in `docs\HEAD.md`; that run's `on_body_shoulders.png`.

**Build:**
- **P1, the measure** (`proportions.py`, read by the head's and the body's gate): from the very file the engine loads,
  hair left out: stature, crown, eye line, chin, shoulder tops (the surface over the two Arm joints), head height and
  width, neck width half way between chin and collar and at the collar. Shares, with starting ranges (tuned at the gate):
  chin above shoulder tops 0.045 to 0.065 of stature; head height 0.125 to 0.140 of stature; eye line 0.925 to 0.945;
  neck width 0.62 to 0.80 of head width; neck at the collar at least 1.15 times its narrowest; crown within 1.5% of the
  body's own height without hair; eye line level and square to the body within 1.5 degrees. A profile per asset
  (`proportions`: `realistic` the default, `heroic`, `as_made` which measures and says but never fails) holds the ranges.
- **P2, the placement.** The chin goes to the shoulder tops plus the profile's share of the body's own stature (0.055
  to start), then the crown is checked against the body's own height. *(Corrected in the build: the share is chosen inside the chin's band to bring the crown as near the
  body's own as the band allows; see the Done note.)* The body's chin and the Neck joint's limit stop
  being anchors and are only reported. If the chin would come within 3 cm of the collar the collar goes down, the head
  never up. Shoulders under 0.80 of stature are said as the body's fault (build 4b), not hidden.
- **P3, the neck's shape.** The template's own widening toward the shoulders is kept under the collar instead of being
  drawn in to a tube; the yoke meets the neck higher at the sides and back than in front and leaves it steeply (a
  trapezius, not a lid).
- **P4, level.** The head's turn and tilt against the body (4 degrees on this run, from the eye centres) taken out at
  the join, about the Head joint.
- **P5, the eyes at rest.** The iris sized from the portrait (iris width against the eye's corners, MediaPipe's iris
  points), kept between 0.42 and 0.52 of the ball's radius; the upper lid at rest over the iris's top tenth. Measured:
  the opening's height over its width (0.28 to 0.40 to start) and no white above the iris at rest.
- **P6, the gate.** P1's numbers in `judged.json`, their fails in `measurement_fails`; one more still, straight from the
  front with lines drawn at crown, eyes, chin and shoulder tops and the profile's bands beside them.

**Done when:** on the first subject the joined figure passes P1 with no hand edit, the old placement (kept as a setting
for the test) fails it by name, and the ruler still is in the run.

**Done note, build 2b with build G (2026-12-11).** Built and checked on the first subject in Polysmith's own renderer
and numpy (quick tests only); the engine and Blender have not run it. "Done when" is met by the numbers on the joined
figure as built in numpy (the head, the cut body and the yoke): it passes P1 with no hand edit; the old placement
(`placement: chin`) fails it by name; the ruler still is in the head set and its lines are drawn by the gate. Whether
it holds in the engine's own file is the next run's to say (`head_steps.bat eyes shapes lod join gate`).

*P1* (`polysmith\body\proportions.py`): measured from the file the engine loads; profiles `realistic`, `heroic`,
`as_made`. On the joined figure of run `20261211-133902_head` it reproduces the review: chin 0.068 of stature over the
shoulder tops, crown 1.8% over the body's own height, the eye line tilted 3.9 degrees and turned 5.5.
*P2* (`head\join.py`, `head.join`): the chin at the shoulder tops (1.363 m on the body) plus a share of the body's own
stature (1.719 m, its hair left out), that share as near the body's own crown as the profile's chin band allows (0.063
here); the body's chin (1.589 m) and the Neck joint's limit (1.524 m) only reported; the collar lowered, never the head
raised, within 3 cm of the chin. The chin comes 11.7 cm lower than the body's own; the new crown is 1.25% under the
body's own height. Measured on the joined figure, old against new: chin over shoulders 0.064 and 0.035, crown +1.8% and
-1.25%, tilt and turn 0 and 0 (P4 applies to both); the old fails on the crown, the new passes every measure.
*P3*: the yoke meets the neck 1.2 cm above its foot in front and 3.2 cm at the sides and behind, leaves it steeply
(power 2.5), rests on the body's own clothed surface (the hair's only where it is the only surface: behind, resting on
what lay under the hair dropped the yoke to the chest) and never cuts into the neck's own widening, which is kept (the
neck is drawn in only where it would stand through the yoke; its foot interpolated between the yoke's 14 rings, 3 mm
inside). Neck at the collar now 1.24 times its narrowest (1.12 before). One small chip of the nape still shows through
the yoke from behind in Polysmith's renderer.
*P4*: the head levelled about its chin before it is placed: 3.88 degrees of tilt and 5.47 of turn taken out.
*P5* (`head\shapes.py`, `head.eyes`, `head.shapes`, `head\export.py`): the iris sized from the portrait (0.364 of the
ball measured, held to the floor 0.42); the eyes at rest set by what shows (see Corrected): openings 0.448 and 0.518
before, 0.379 and 0.378 after (0.68 and 0.80 of eyeSquint, and 0.14 of the right blink, moved into the rest pose), no
white above either iris; both blinks still close (0.3% and 0% left).
*P6* (`head\gate_head.py`, `gate\gate_head.gd`, `gate\head_sets\head.json`): the proportions in `judged.json`, their
fails in `measurement_fails`; `on_body_ruler.png`, orthographic, framed by Polysmith, the lines drawn after.
*G1*: `folds` and `inner_parts_showing` in the head's shape checks (first subject: 0.29% against 0.3%, and 0 pixels),
the eyes at rest, and the proportions. *G2*: `compare\<still>.png` for every front still (checked on run
`20261211-133902_head`'s stills: same framing). *G3*: `tests\test_figures.py` in `test_all.bat`: MakeHuman's CC0 base
body passes, the same with its head 5 cm higher fails (on the crown). *G4*: `weight` in `judged.json`; the first
subject's principal head is 13 surfaces, 13 pictures, 161 MB of texture uncompressed and a 28.5 MB file, against a
starting budget of 6 surfaces and 64 MB (said, not failed: the sheets are not merged yet).

*Corrected on the way.*
- P1's ranges are wider than the starting ones: MakeHuman's own base body, the known-good figure, reads chin 0.028 over
  its shoulder tops, head 0.140 and neck 0.60 of its head's width, outside 0.045..0.065, 0.125..0.140 and 0.62..0.80.
  Now 0.025..0.065, 0.120..0.145 and 0.58..0.82 (the long neck still fails; so does the old placement).
- P1, shoulder tops: "the surface over the two Arm joints" is taken as the highest body surface within 2.5 cm of each
  joint, across. The exact line straight over the joint (written, `surface_over`, not used) meets the first subject's
  body 8 cm under its Arm joints (a generated body's joint can sit off its shoulder); a 5 cm reach caught the clothes
  climbing toward the neck.
- P2: "the profile's share (0.055 to start), then the crown checked" left this body's crown 2% under its own height
  (its shoulders sit at 0.79 of stature: said as the body's, build 4b). The share is now chosen inside the chin's band to
  bring the crown as near the body's own as the band allows.
- P5: the template's lid landmark points sit on the lid skin, millimetres outside the opening (by them the opening was
  0.62 and 0.72 of its width; by what shows, 0.45 and 0.52). The eyes at rest are measured and set by what shows. The
  stare was the lower lid (no white above the iris; white below): eyeSquint, ARKit's lower-lid raise, is the shape moved
  into the rest pose first.
- G3's second wrong figure (a bare patch of scalp) belongs to the hair's set.

*Not tested:* the engine (the ruler's orthographic camera, the new stills), Blender (the levelled head, the taller
yoke), MakeHuman's head (its fit still folds; build 2b's measures will now fail it by name: `folds`,
`inner_parts_showing`).

*The gate on it* (run `20261211-143252_head`, after `head_steps.bat eyes mouth shapes lod join gate`; `test_all.bat
only=figures` passed). In the engine's own file every proportion passes: chin 0.048 of stature over the shoulder tops
(1.390 m), crown 1.698 m against the body's own 1.719 (-1.25%), head 0.134, eye line 0.931, neck half way 0.80 of the
head's width and 1.24 times its narrowest at the collar, eye line level and square (0.01 degrees). The eyes at rest pass
(0.379 and 0.378, no white above the iris) and read as the portrait's beside them; the ruler's lines and bands land
where they should; the weight is said over budget (13 surfaces, 161 MB). Failed by measurement on one thing, `folds`
0.345% against 0.3%: most of it the ears' own curl (an ear's rim faces away from a front camera on any real ear). The
ears are now left out of that measure (0.25% on this head). The look: the neck's foot shows a ragged edge where the yoke
meets it in front, and a fleck of the nape through the yoke behind. The yoke now meets the neck 1.8 cm above its foot in
front and 3.6 cm at the sides and behind (was 1.2 and 3.2: under the band the neck's conform leaves crumpled); higher
still, the neck at the collar measured 1.14 times its narrowest, under the 1.15 asked. Checked in numpy: every
proportion still passes. Next: `head_steps.bat shapes lod join gate`.

#### Build 2c · Skin

Moved into its own phase the same day: see **Phase 8 · Skin** (S1 to S10 are its K3 to K15).

#### Build 3b · Hair that is judged against its target

**Why.** Run `20261211-132714_hair` passes every number (scalp showing 0.0) and its stills show a crumpled, mirror-bright
lump on the crown, strips that read as blades, and a speckled cut-out; the second subject fails on 9% scalp showing and
a shell of 10,595 triangles. The numbers measure cover, not whether the hair looks like the target's.

**Needs:** Phase 3 as built. **Folders:** `polysmith\hair\`, `polysmith\ops_hair.py`, `gate\gate_hair.gd`,
`gate\hair_sets\hair.json`, `docs\HAIR.md`. **Read:** this build; `docs\HAIR.md`; that run's `front.png`, `back.png`,
`hairline_close.png`.

**Build:**
- **L1, likeness.** From the gate's own six cameras: the hair's outline in the result against the target's (overlap
  0.85 to start), mean colour per view, and how crumpled the shell is (its normals against the smoothed shell's).
- **L2, the shell.** Within 15 mm of the scalp it follows the scalp at its own offset (no lump); normals smoothed;
  rougher and less anisotropic to start (0.65, half strength), tuned at the gate.
- **L3, the cards.** A width limit (18 mm at principal to start); narrow strips at the outline and hairline, wide ones
  only inside; each tile's cut-out feathered by strand density.
- **L4, drawn as a game draws it.** Alpha scissor with alpha-to-coverage under MSAA, or alpha hash with temporal
  anti-aliasing and enough settle frames: whichever the delivery contract names, the gate uses the same and records it.
- **L5, mend before failing.** A shell over budget is collapsed again; scalp showing past the limit gets more strands
  there, once; a hair that still fails L1 goes to the library route fitted to the target's outline, and says so.

**Done when:** the first two subjects pass L1 with no hand edit, and the run that passes today's numbers fails L1.

**Done note, build 3b (2026-12-11).** Built L1 to L5; tested by Polysmith's renderer in this shell (quick tests only;
the engine's stills not taken). **"Done when" is half met**: the run that passed every number fails L1, and the first
subject passes it, but the second subject (the vintage waves) fails L1 on outline.

*Built.* `polysmith\hair\likeness.py` (L1): from the gate's six measuring cameras, the hair's outline against the
target hair's, each hidden as a viewer sees it (the result by its head and the target's own body, the target whole);
agreement within 2 pixels of 384 (the share of both sides' pixels the other covers nearby), the worst view judged
against 0.85; mean colour per view against 0.10; crumple: the shell's faces within 25 mm of the scalp against their
neighbourhood's normal (four rings), 90th percentile against 25 degrees. Where the target is open behind (no surface
over the fitted head) neither side counts. In `hair.gate`'s numbers (`likeness`, a picture `gate_likeness.png`: target,
result, and where each lacks the other), its fails among the numbers' fails; limits in `gate\hair_sets\hair.json`
under `likeness`. L2 (`shell.py`): the generated surface within 30 mm of the scalp is set aside and one smooth sheet
over the scalp put in its place at the hair's own smoothed height, collapsed to a quarter of the budget; the template's
folded skin (an ear's rim) is left out of it; the shell is wound consistently piece by piece and each piece turned to
face away from the head, and drawn both sides; normals smoothed; roughness 0.65 and anisotropy 0.3 (strips 0.35) to
start. L3 (`cards.py`): no strip wider than 18 mm at principal (crowd 30, named 24, film 14), half that within 12 mm of
the outline or hairline (the split's open edge, the scalp's edge); a tile's cut-out feathered across by strand density;
strands past a narrowed strip's side left out rather than piled on its edge; a strip's colour is the median of 48
target faces where it lies (it was the mean of 6: skin-coloured blotches came through). L4 (`gate_hair.gd`,
`hair.json`'s `draw`): the delivery contract names hashed cut-out (section 9.2), so the gate draws alpha hash under
temporal anti-aliasing with 16 settle frames (was 4), reads the sheen from the set and records it all in the result's
`draw`. L5 (`recipe.hair`'s mend): a shell over its limit made again below it with what stands on it; scalp showing
past its limit gets strands again with half as many seeds more, once; a hair failing L1 is tried in the library fitted
to the target's outline (`hair.fallback` `fit: outline`: stretched across and front to back by the outlines' spans,
and down below the eyes) and kept only if it does better, otherwise rolled back (moved, not deleted) and the made hair
fails by name. Ledger: `polysmith_hair_likeness`; quick tests `test_crown_lies_smooth`, `test_strips_within_width_limit`
added to `tests\test_phase3.py`, which now takes the test subject's hair, not the newest hair asset.

*Tested here.* The run that passed today's numbers (`20261211-132714_hair`, its model kept under `_moved`): fails L1 on
the crown, 131 degrees at the 90th percentile; outline 0.95 and colour 0.004 pass. The first subject, its chain made
again: every number and L1 pass (outline 0.98, colour 0.009, crown 6.9 degrees; scalp showing 0.0007; Hair 5,000 and
HairCards 9,532 triangles; strips 7.3 mm at the median, 18 mm at most). The braided subject: passes too (0.97, 0.021,
7.2 degrees). The second subject (loose vintage waves): fails on outline from the left, 0.83 (front 0.97, right 0.91,
back 0.94); the mend tried the library (`long01` fitted to her outline): outline 0.40 and scalp showing 0.55, so it was
rolled back. `tests\test_phase3.py`: 6 of 6 pass.

*The plan was wrong in three places, fixed here and said.* (1) L2's 15 mm reached a tenth of a crown whose hair is
13 mm thick at the median, and setting vertices to a smoothed height left the generated crown's doubled locks folded
on each other: the crown is replaced by a sheet over the scalp within 30 mm instead. (2) L1's "overlap" as
intersection over union fails a good hair on outlines a pixel or two apart and on hair the target's own shoulders hide:
agreement is counted within 2 pixels, each side hidden as a viewer sees it. (3) L5's library route, followed blindly,
swapped a hair at 0.83 for one at 0.40: the library is kept only when it does better.

*Fixed on the way.* The shell had been wound face by face to face out (Phase 3's engine fix): a lock's underside
rightly faces the head, and 2,900 edges ended up wound against their neighbours; now consistent by piece. `hair.strands`'
`seeds` and `hair.cards`' `cards` changed the module's table for the rest of the process; now for that run only.

*Where it stopped.* The second subject's outline from the left (her model's left side is ragged and partly open; the
made hair's cards hang where the target shows gaps) is not mended: the next step is reading which pixels disagree
(`gate_likeness.png`) and deciding whether the limit or the hair is wrong there. The engine stills after build 3b
(`hair_steps.bat curves gate`, per subject) are still to take and judge.

#### Build 3c · Hair that holds its shape and its look

**Why.** After build 3b the first and the braided subjects pass every number and likeness by Polysmith's renderer, but:
twice on 2026-12-11 the numbers passed while the engine's stills showed a bare crown (springs swinging the crown off the
skull; shell faces wound inward), and nothing measured either; the stills after build 3b are not taken yet. The third
subject (loose vintage waves) fails likeness on outline from the left (0.83): build 3b's crown sheet replaced her
sculpted waves at the temple (her side volume gone, the sheet riding high over the top). Strip textures are drawn from
our own guide strands as thin lines and read as streaks close up; colour comes from a generated model's blotchy texture,
not the portrait; waves become combed strips; the curly route to the library is still not shown on real curls.

**Needs:** Phase 3 and build 3b as built; the three hair subjects (`hair_<head asset>`; the second and third named in
`local\hair_subjects.json`); the picture.edit ability on the art ComfyUI (card through the lock, one job at a time);
Blender on the owner's computer. **Folders:** `polysmith\hair\`, `polysmith\ops_hair.py`, `gate\gate_hair.gd`,
`gate\hair_sets\hair.json`, `blender\` (new hair scripts), `hair_steps.bat`, `tests\test_phase3.py`, `docs\HAIR.md`.
**Read:** this build; `docs\HAIR.md`; build 3b's Done note; on each subject the newest `gate_likeness.png` and the
newest engine stills (`logs\runs`, newest `*_hair_steps_*`; find them, do not ask for them).

**Build** (in this order; each is tested on all three subjects before the next):
- **C1, the gate catches what the engine shows.** Three numbers, each from a failure seen on 2026-12-11: the share of
  the shell's area wound to face the head where it lies over the skull (after the piece-by-piece winding; limit 0.1 to
  start); spring joints that start inside a collider (limit 0); and the crown's drop: a small spring step of our own
  (the same stiffness, drag and gravity as `hair_sway.json`, 60 frames) run on the chains, the shell's vertices within
  30 mm of the scalp moved by their weights, the 95th percentile of how far they move (limit 5 mm to start). All three
  in `hair.gate`'s numbers and fails.
- **C2, the stills read every time.** The set gains a close crown still from above and a profile against the light;
  after every engine gate the session reads the stills itself (all of them, not a sample) and writes what it sees into
  the run's `judged.json` as `seen` (one line per still: what is wrong, or "nothing seen wrong"). A look is still the
  owner's to give; `seen` is what the session saw, never a verdict.
- **C3, the crown replaced only where it is crumpled.** The generated surface within the zone is kept where it is
  smooth (its faces within L1's crumple limit of their neighbourhood) and only the folded patches set aside; the crown
  sheet fills only those patches and their 5 mm border, at the hair's own height without the 30 mm clamp where the
  kept surface around it is higher. Done for this step when the third subject passes L1's outline on every view with
  no hand edit and the first two still pass.
- **C4, strip textures with real hair in them.** Either, chosen by a side-by-side on the first subject (the choice and
  its reason written in `docs\HAIR.md`): (a) the shared tiles rendered in Blender from its hair curves (clump, frizz
  and curl nodes; colour, alpha, normal, flow), a .bat on the owner's computer; or (b) each shared tile made into
  "strands made clear" by picture.edit (FLUX.2 [klein] on the art ComfyUI), its outline and flow kept (an edit that
  moves the cut-out by more than 2 pixels is refused). Ledger entries for what is used, read at the source.
- **C5, colour from the portrait.** The portrait's hair (MediaPipe's hair segmentation if its licence reads clean, else
  the head's own portrait landmarks plus colour) gives the hair's colour statistics: mean and spread in a perceptual
  space, and how shadow and highlight sit along the strand. The shell's colour map and the strips' vertex colours are
  moved to match (a transfer of mean and spread, the generated texture's own detail kept). L1 gains `portrait_colour`:
  the front view's hair colour against the portrait's (limit 0.10 to start).
- **C6, the portrait's outline as a second target.** From the front camera fitted to the portrait (head.fit's own
  alignment), the hair's outline in the result against the portrait's hair outline; L1 judges both, the generated
  model's and the portrait's, and says which one fails.
- **C7, waves and curls kept.** Strands grouped into clumps that share a wave's period and phase (measured along each
  strand); a strip follows its clump's own wave instead of the cluster's mean, which flattens it; the tile drawn with
  the clump's wave. The curly route shown at last: a tight-curl subject (the owner picks one) goes to the library by
  rule and is fitted to its outline (L5), and its likeness is measured like any other.

**Done when:** on the three subjects the engine's stills show no bare crown and no flung strips and C1's numbers pass;
the third subject passes L1 against both outlines with no hand edit; strip textures (C4) and colour (C5) are in use and
each is shown better than before on a side-by-side still the owner can judge; and one tight-curl subject has gone
through the library route with its likeness measured.

**Done note, build 3c (2026-12-11).** Built C1 to C7; tested by Polysmith's renderer in this shell and by the engine
on the owner's computer (`hair_3c.bat`, runs `20261211-191619` to `20261211-200010` `_hair_steps_`). **"Done when" is not
met**: the engine's stills still show a bare head on the wavy subject and strips flung out while the head turns; the
tight-curl subject went through the library route with its likeness measured, and fails it.

*Built.* C1, `polysmith\hair\hold.py`: three numbers in `hair.gate` (`hold`, limits in `hair.json`): shell area over
the skull wound toward the head (0.1), spring joints starting inside a collider (0), and the crown's drop under our own
60-frame spring step with `hair_sway.json`'s settings (5 mm at the 95th percentile). Checked against the runs that showed
a bare crown on 2026-12-11 (stages 11, 28, 31, 38 of the first subject): all four fail all three (inward 0.11, 16 to 20
joints inside the head, drop 45 to 112 mm); today's hair passes. C2: `crown_close` and `profile_against_light` in the set
(`gate_hair.gd` moves the key light for a view that asks); `hair.seen` writes what the session saw, one line per still,
into the run's `judged.json` (done for all five engine runs of this build). C3, `shell.py`: the crown sheet's height is
now the hair's outer surface marched out along each scalp normal (build 3b took the distance to the nearest hair, which
on the wavy subject lay *under* the template's scalp for half its scalp vertices, so the sheet rode high: that was her
outline fault, not her temple waves). `crown: patches` keeps the smooth generated crown and replaces only crumpled
patches; it is not the default (see Corrected). C4, `hair.tiles` and `blender\hair_tiles.py`: the shared tiles grown as
Blender hair curves along each tile's own strands (`tile_strands.npz`, saved by hair.cards), 30 clumped children each,
rendered by Cycles with the Principled Hair BSDF; or repainted by picture.edit. Chosen: Blender (`docs\HAIR.md`). C5,
`portrait.py` and `hair.look`: the portrait's hair found from the head's own landmarks and colour, its CIELAB statistics;
the shell, atlas and strip colours moved to them (Reinhard et al. 2001, the spread's change held to 0.5 to 1.25). L1
gains `portrait_colour`. C6: a camera fitted to the landmark pairs; the hair's outline against the portrait's hair; each
fail says `[the generated model]` or `[the portrait]`. C7: each strand's wave measured; strands clustered with their
phase; a wavy clump's strip follows its medoid with 24 segments. `hair.route` gains the generated crown's own crumple
(median over 32 degrees: tight curls), and the recipe sends such hair to the library fitted to its outline, then
`hair.look`. Ledger: `polysmith_hair_hold`, `polysmith_hair_portrait` (patent look recorded), `polysmith_hair_look`;
`docs\RESEARCH_LEDGER.md` 6.5. Quick tests in `tests\test_phase3.py` (hold, portrait, colour transfer).

*Numbers* (Polysmith's renderer; outline worst view / crown p90 / portrait colour / portrait outline): first subject
0.98 / 6 / 0.003 / 0.95; braided 0.97 / 8 / 0.001 / 0.68 (fails, see below); wavy 0.93 (was 0.83) / 13 / 0.001 / 0.83.
Waves: the strands carry only 1.2 to 2.2 mm of wave at the median; the strips keep about 85% of it.

*What the engine showed* (the `seen` lines in each run's `judged.json`). First subject: no bare crown; the Blender tiles
put visible strands in the strips; the colour moved toward the portrait's violet but magnified the shell's pale
blotches into speckles over the crown (fixed: the spread's change was allowed up to 2, now 1.25; not yet seen in the
engine); a torn parting and a pale band at the nape, both there before this build. Braided: grey-green hair where the
braid is golden, a dark ragged clump of strips at the nape, ragged white gaps at the front hairline. Wavy: **the head bare
from the forehead over the left of the crown and behind**, dark mirror-bright crumpled locks at the side, a pink-striped
fan on the crown, strips flung out while turning. Every number passed for her: outline leaves out target hair lying
under the fitted head's skin (its open-target rule). The fault in the number is fixed: L1 gains `bare` (the head's skin
showing where the target has hair, hair under the skin by up to 30 mm included; worst view 0.63 on her, limit 0.25 to
start, the first subject 0.20). The hair's own fix is partial: skin above the eyes with the target's hair under it now
gets the crown sheet (95 vertices on her), which did not move her number; most of her bare head is lower, where the
template's skull and neck are larger than the generated hair (a head lane fault, reported, not changed). Tight curls
(strands route, before the route rule): crumpled shards everywhere, the model's dark clothing taken as hair over the
shoulders, a panel flung over the head while turning.

*The plan was wrong, fixed and said.* (1) C3's premise: the third subject's fault was the sheet's height, not the
loss of her waves; and keeping the smooth generated crown gained at most 0.005 of outline while leaving the crown two to
four times as crumpled (subject one 24.5 against 6.1 degrees), so one sheet stays the default. (2) C7's premise: the
waves are lost before the strips (in the field and the strands, smoothed at about a centimetre); a strip following its
clump keeps what the strands have, little. (3) The route rule could never see tight curls: strand turning (13 degrees a
centimetre) and flow coherence (0.58) come from that same smoothed field. (4) C6's portrait outline is limited by its
camera: fitted from landmarks it sits 10 to 18 px off (a perspective fit was tried: no better), and the mask can take a
shadow on the backdrop; the braided subject fails it at 0.68 mostly for that reason, and is left failing by name. (5)
C4 (b): picture.edit with the cut-out kept to 2 px can only shade the strokes already drawn; it added nothing a viewer
sees (`tiles_side_by_side.png`, third row).

*Tight curls (C7).* The owner's pick, made today: a new head asset and hair asset from the forge's head model. The
library route, fitted to her outline (afro01, the library's only tight-curl style): outline 0.64 from the front, bare
0.50, the library mesh wound toward the head (0.31), portrait colour 0.005; it fails likeness by name. The strands route
did 0.94 on outline but is shards. Neither is usable; the library needs a ringlet style.

*Not done or not seen.* The engine after the last fixes (the speckle clamp, the route rule, the bare number, the curl
subject's library hair): `hair_3c.bat` again. Faults outside the hair lane, for the owner: the head fit's skull and neck
larger than the generated model's hair (the wavy subject: half her scalp has the hair under the template's skin); the
braided and wavy heads have no skin texture yet in the engine (head.fit only). Open in the hair lane: the split takes
dark clothing as hair on the curl subject; the torn parting and the nape band on the first subject; the braided
subject's dark nape clump.

*After the Done note (2026-12-12): the split.* The curl subject's split had taken her dark robe as hair: its colour ran
from her dark brown curls through the collar's shadow into near-black cloth in steps the growth allowed. Below the jaw
(110 mm under the eyes) the split now cuts the hair into pieces and judges each whole by its lightness against the skull
hair's and its texture grain (`face_grain`; numbers in `docs\HAIR.md`, R1). On the four subjects: the curl subject's
robe (1,261 cm², lightness 1.8 against her hair's 6.9, grain 1.85) left out; on the wavy subject a piece of her dress
(117 cm², 0.7, 1.81) left out and her hanging curls kept (827 cm², 2.9 against 12.7, grain 3.18: kept by their grain);
on the braided subject the dark clump at her nape that the engine showed (91 cm², 6.1 against 27, grain 2.65) left out;
the first subject unchanged. The hair made again on the three that changed. By Polysmith's renderer: the curl subject's
outline against her generated model 0.88 to 0.96 (was 0.64; the robe no longer counts as her hair), bare 0.0; the wavy
subject's portrait outline 0.80 and bare still 0.62 behind (build 2d); the braided subject passes everything but the
portrait outline (0.65, its camera). The curl subject's library style (afro01) still fails: wound toward the head over
0.31 of the skull (its curled cards have no outside to turn to; turning each card by its area changed nothing) and the
portrait outline 0.68; the library needs a ringlet style. hair.fallback now turns a library mesh to face away from the
head piece by piece. Not yet seen in the engine (`hair_3c.bat`).

*Ringlets (2026-12-12).* The library has no ringlet style, so `hair.ringlets` makes them (`polysmith\hair\ringlets.py`,
ledger `polysmith_hair_ringlets`; its patent look is still to make): helicoid ribbons round hanging axes taken from the
hair's own guide strands, laid on a smoothed shell, kept off the face, a cap under them. The recipe now sends tight curls
there. On the curl subject (by Polysmith's renderer): 136 ringlets, 17,054 triangles, median 108 mm long; outline
against her generated model 0.87 to 0.95 (the afro scored 0.64 to 0.80 on the same split), crown 11 degrees, scalp
showing 0.0003, hold passes. In front it reads as a curly bob with ringlets framing the face, where the afro read as a
tall box. Still to do: the hairline's edge is a dark sawtooth (the cap's coarse border); the top shows the shell's
mottled generated texture between sparse ringlets; the portrait outline was 0.66 before the cap (not measured after:
likeness now takes longer than this shell allows on her, the engine run will say); the ringlet tile is drawn here, not
rendered (Blender's tile render is the next step for it). Not yet seen in the engine (`hair_3c.bat`).

*The engine, then build 2d's skull (2026-12-12).* `hair_3c.bat` (runs `20261211-232336`, `-233519`, `-234332`,
`-234831`) and build 2d's `skull_2d.bat` (new hair assets on the new skull, runs listed in `local\run\skull_2d_last.json`)
were read still by still (`hair.seen` lines on every run). What holds: no crown is bare on the first subject; the
split's below-the-jaw rule took out the curl subject's robe, the wavy subject's dress piece and the braided subject's
nape clump; ringlets read as curls from the front; `hair.new` now carries an earlier asset's marks when it stands on
the same generated model (by its sha256; all three subjects carried theirs: the parting, the braid with 13 others, six
not-hair marks). What does not: the wavy subject's head stays bare from the forehead over the left of the crown on both
skulls, so the new skull (hair under it now 2.4 to 2.7%) did not cause it; the braided subject's front hairline is
ragged with white gaps; ringlets leave the shell's smooth mottled dome showing on top and at the sides. Two plan faults,
fixed: (1) `bare` judged views where the target has almost no hair (a model made from a front portrait seen from
behind: the wavy subject's back view, 0.62, on a few hundred pixels); a view whose target hair covers under
`OPEN_VIEW_SHARE` 0.25 of the head's outline is now not judged, and says so (`bare_judged`). The build 2d session read
those pixels as the inside of an open model; they are target hair 0 to 23 mm under the skull, front-facing, so the
winding test it suggested cannot tell them apart and was not kept. (2) `bare` passed the wavy subject's front at 0.24
while the still plainly shows bare skin: the number measures against the generated model, which itself paints her front
crown in warm highlights (rgb 108,71,65 against hair 23,8,6 and skin 178,126,95) that the split reads as skin, so the
scalp stopped short and nothing covered it. The split now takes the portrait as a second witness
(`portrait.scalp_seen`): template vertices facing the portrait's camera, inside its hair mask shrunk by 12 px, 20 mm
above the eyes and up, are scalp too (310 vertices added on the wavy subject, scalp faces 2,902 to 3,376; 112 and 50 on
the braided and first subjects). Seen in the engine (`hair_3c_scalp.bat`): no visible change on any subject. The
wavy subject's bare skin is a wedge from her left temple over the crown, on the side of the head, which the portrait sees
only at a grazing angle and the generated model paints skin-like: neither witness reaches it. Open: the scalp should come
from a fitted hairline (the portrait's over the forehead, a standard one from temple to nape), with colour and portrait
only taking scalp away, not adding it.

#### Build 2d · The skull under the hair

**Why.** Build 3c's engine stills (run `20261211-195956_hair`, the wavy subject) show the head's own skin bare from the
forehead over the left of the crown and behind, with the hair lying under it. head.fit keeps the template's skull where
the target shows hair (H3, H4), so where the generated hair lies flatter than the template's skull (sculpted waves pressed
to the head, a high hairline swept over), the skull stands out through the hair. Measured from the hair lane (each scalp
vertex against its nearest point of the generated hair, signed by the vertex's normal; a rough measure, D1 makes it
exact): the wavy subject has the hair *under* the template's skin
at 51% of her scalp vertices; the braided 52%, but shallow (about 2 mm at the median); the first subject 10%; the curl
subject 13%. L1's new `bare` number (the head's skin showing where the target has hair, hair under the skin by up to
30 mm included) reads 0.63 behind and 0.27 in front on the wavy subject, 0.20 in front on the first. The hair lane cannot
fix this from its side: its crown sheet already covers skin with hair under it above the eyes (95 vertices on her, no
change in the number); most of the bare skin is the skull's lower back and the neck. *(Corrected in the build: the 51% came from a
nearest-point measure that took the inside of the generated model, open behind, for hair under the skull. Measured along
each normal, ears left out, it is 2.7%; the bare back is where her model has no hair at all. See the Done note.)*

**Needs:** Phase 2 and build 2b as built; the three hair subjects' head assets (the test subject, and those named in
`local\hair_subjects.json`: braided, wavy, curls).
**Folders:** `polysmith\head\fit.py` (and whatever of `polysmith\head\` the fit needs), `polysmith\ops_head.py`,
`docs\HEAD.md`; to measure, `polysmith\hair\likeness.py`'s `bare` read only.
**Read:** this build; the H3, H4 row of `docs\HEAD.md`; build 3c's Done note; the wavy subject's `gate_likeness.png` and
the engine stills of run `20261211-195956_hair` (its `judged.json` has a line per still).

**Build:**
- **D1, measure it in the head lane.** After head.fit, per scalp vertex (the template's skin above the nape's line and
  above the hairline), the generated model's hair surface along the vertex's normal, signed: the share of scalp vertices
  the hair lies under by more than 2 mm, and how deep (median, 90th percentile), in `fit.json` and the fit's pictures (a
  map of the head coloured by it).
- **D2, the skull fitted under the hair.** Where the target shows hair, the skull is kept as the template's shape but
  never outside the hair: it is drawn in (smoothly, the same Laplacian smoothness as the wrap) to lie at least a
  minimum hair thickness (3 mm to start) inside the hair's outer surface, and never inside a floor of plausible skull
  (the template's own skull shrunk by at most 12% about its middle, so a flat-pressed style does not make a pinhead).
  The face, the ears, the hairline's band and the neck's front are untouched; the neck behind is drawn in the same way
  where the target's hair hangs over it.
- **D3, what follows.** head.lod, head.join and the hair lane read the new skull as they read the old: the hair lane's
  stages are run again on each subject after the fit (`hair_3c.bat` does it with `subject=...` steps; give the owner the
  exact lines).

**Done when:** on the wavy subject the share of scalp vertices with hair under the skin by more than 2 mm is under 5%,
the hair lane's `bare` number passes on all three subjects (limit 0.25 to start) and the engine's stills after the hair is
made again show no bare head; the face's landmark error is no worse than before on all three; build 2b's proportions
still pass on the first subject.

**Done note, build 2d (2026-12-11).** D1 and D2 built and checked on the three subjects in numpy, quick tests only; D3 is
a .bat for the owner (`skull_2d.bat`), not run yet. **"Done when" is not met, and cannot be from the head lane alone**:
its first part is met (the wavy subject's share is under 5%), the face's landmark error is unchanged on all three, and the
first subject's crown moves 1.1 mm (build 2b's proportions should hold: its crown was -1.25% of a -1.5% limit; the gate
says). The `bare` number and the engine's stills wait on the hair made again, and on two hair-lane faults below.

*D1* (`polysmith\head\under_hair.py`, `measure`; in `fit.json` as `under_hair`, before and after, and `under_hair.png`):
per scalp vertex (the template's skin above the nape's line, and on the face only above the forehead's: the hair lane's
own scalp), a ray along its normal from 30 mm inside to 60 mm outside against the target's hair (Moller-Trumbore); the
hair's outermost surface where met, in real millimetres. The hair is the hair lane's split of the target (the newest
hair asset of the head, read only), else the fit's colour mask. Two rules found on the way: a surface counts only where
it faces out as the skin does (the inside of a model open behind otherwise reads as hair under the skull), and the ears
are left out (hair under an ear is right; ICT's ears are dense, a third of the "scalp" by count). Before (the template's
skull, today's fit), with the split: the first subject 3.1% of its scalp under by more than 2 mm (median 12 mm deep),
the braided 10% (shallow, over the whole crown), the wavy 2.7%. On the wavy subject only about 40% of the scalp meets
any hair: her generated model has hair only over the front and sides; its back is open.

*D2* (`draw_in`, in `head.fit` after the carry, so no part carried by the skin moves; `skull: hair` the default,
`skull: template` the old way): where the hair's outer surface lies less than 3 mm over the skin, the skin drawn in to
3 mm under it, three rounds of measure and solve with the wrap's Laplacian (smoothness 5), never inside the aligned
template shrunk by 12% about the skull's middle; held: the face below the forehead's line, the ears, the neck's front;
eased in over 12 mm from them; the neck behind drawn in down to 110 mm under the eyes. After, the same measure: first
subject 2.9%, braided 0.7%, wavy 2.4% (what is left on her lies 21 mm under, held by the floor). Landmark error the same
with and without (0.0731, 0.0741, 0.0916 of the eye distance). Moved: up to 12 mm (90th percentile 5 to 9 mm); the
crown down 1.1, 4.1 and 2.7 mm; no vertex of the eyes, teeth, mouth socket or lashes moves (a first try before the carry
moved the mouth's socket 5 mm through the skin round it: fixed by the order).

*D3.* `skull_2d.bat`: head.fit and the head chain to the gate on the first subject (build 2b's proportions are judged
there), then on each subject head.fit and the hair made again on a new hair asset (`hair.new` copies head.fit's result
in; there is no other way to give a hair asset a new skull) and gated; it lists what it made into
`local\run\skull_2d_last.json`. Quick test: `tests\test_phase2_skull.py` (the ray measure on spheres: outside, under,
and the inside of an open model not taken for hair).

*Corrected on the way.*
- The plan's premise. The 51% was a nearest-point measure; on an open model the nearest hair to the back of the skull is
  the inside of the hair in front. With `bare` read against today's hair and the drawn-in skull (no hair made again), the
  wavy subject's worst view is behind (0.62 with the old skull, 0.70 with the new): the target's hair seen from behind
  is the inside of her front hair, which `bare` counts as hair the head should show. Drawing the skull in cannot pass
  that; the hair lane's measure has to leave out target faces seen from behind (a fault in `polysmith\hair\likeness.py`,
  not changed here). Her front view (0.22) is hair the result lacks where the target's hair lies 5 to 15 mm *over* the
  skull (top left of the arc): the hair lane's.
- `head.fit`'s distances (`distance_mean_mm`, `skin_distance_mm`, the distance picture's scale) were in the generated
  model's own units (on the wavy subject one of them is 0.48 m, so a "millimetre" there was 0.48 mm); now real
  millimetres.

*Not tested:* the engine, Blender and the hair made again on the new skull (`skull_2d.bat`). Faults in the hair lane, for
the owner: `bare` counts the inside of an open model as hair; a new hair asset does not take the old one's marks (the
braided subject's braid and not-hair marks, the wavy subject's not-hair marks), so `hair.new` on a new skull loses them.

*The owner's run (2026-12-12, `skull_2d.bat`, runs `20261212-000440` to `20261212-005832`).* Every step finished.
- The first subject's head gate: every proportion passes (chin 0.048 of stature over the shoulder tops, crown -1.32%
  of the body's own, head 0.133, eye line 0.932, neck 0.76 and 1.19); it fails on `folds`, 0.62% against 0.3% (0.25% on
  the last run before). The draw-in caused it: the hair lane's scalp line counts the cheeks and jaw below the eyes as
  scalp where long hair hangs over them, and drawing them in folded the jaw (0.17% on the fit alone, 0.54% after). Fixed:
  below the eyes, skin less than 75 mm behind the eyeballs' centres is face, never scalp (`CHEEK_BACK_MM`). On today's
  fits: folds 0.16%, 0.005% and 0.025%; hair under the skin by more than 2 mm, template's skull and drawn in, first
  subject 0.4% and 0, braided 10.2% and 0.7%, wavy 2.2% and 0.2%; landmark error unchanged. Not yet in the engine.
- The hair gates: the first subject passes every number; the braided fails only on its outline against the portrait
  (0.66, its camera, as in build 3c); the wavy fails on `bare` 0.28 from the left (limit 0.25). Behind she now reads 0:
  `bare` behind was 0.62.
- Seen in the stills. First subject's hair: no bare head anywhere; a torn seam along the parting on the crown. Braided:
  crown and back covered; bare skin at the front hairline and both temples, the strips stopping short of the forehead's
  edge in ragged steps; the dark clump at the nape. Wavy: the back and the lower skull covered by a dark shell (bare
  before); still bare from the forehead over the front of the crown and at the left temple, strips crossing it in a few
  lines; the pink-striped patch on the crown; dark mirror-bright crumpled locks at her left; strips flung out turning.
  Her bare front is where the target's hair lies 5 to 15 mm *over* the skull (D1's map): the hair lane's to cover.
  First subject's head: the jaw's fold is not plain to the eye at this size; the faces, eyes, mouth and neck read as on
  the last run.
- Next: `skull_2d.bat` again (the cheek fix changes the skull; each subject's hair is made again on a new asset).

#### Build 4b · The body at take-in

**Why.** The first subject's body arrives with long hair over its neck, shoulders and back; that one fact is behind the
hair removal, the shoulders' cut, the yoke and "no skin-coloured body at the collar" in the join. In the whole-person
run `20261211-110931_body` slabs of that hair still hang from the shoulders and a pouch pulls into a spike in the deep
squat, with no measurement failing.

**Needs:** Phase 4 as built; build 2b's `proportions.py`. **Folders:** `polysmith\ops_body.py`, `polysmith\body\`,
`gate\gate_body.gd`, `docs\BODY.md`, `docs\START_PICTURE.md`. **Read:** this build; `docs\BODY.md`.

**Build:**
- **T1, measured at `body.new`.** P1's shares on the body as it arrives, and how much of its neck and shoulders its own
  hair covers; said plainly, failed only by the profile.
- **T2, `body.proportions`.** Neck length and shoulder height brought into the profile's range by moving the joints at
  rest and baking the new rest (the skin follows; at most 4 cm; the motions, which turn joints, are kept).
- **T3, the start picture.** `START_PICTURE.md` asks for a body with the hair up or none and the neck and shoulders
  clear; a body that arrives so skips the hair removal and the yoke and keeps its own shoulders.
- **T4, what is left over.** In `body.gate`: faces in the body's hair colour still on it after a join (fail); stretch
  (an edge's length posed over at rest, 99.5th percentile per pose, 2.5 to start); small stiff pieces (a holster, a
  pouch) given one bone.
- **T5, one material no longer** (done in Phase 8, K19, if that comes first). Roughness by region from marks or by rule (skin, leather, cloth), so skin does not
  shine as leather does.

**Done when:** the first subject's body is measured at take-in, corrected by T2 into range, and the whole-person run
fails by name on the hair left over and the spike until they are gone.

**Done note, build 4b (2026-12-11).** Built and checked on the first subject in numpy, quick tests only; Blender and the
engine have not run it. "Done when", by the numbers: the first subject's body is measured at take-in (shoulder tops 0.793
of stature, the neck 0.075, its hair over 61.9% of its neck and shoulders; the same 1.719 m and 1.363 m build 2b found),
`body.proportions` brings it into range (shoulders up 1.9 cm, the neck 2.3 cm shorter: 0.813 and 0.055, nothing still
out), and on the whole-person run `20261211-110931_body`'s own file the gate's new measures fail by name on the hair
left over (5,752 faces, 15.4%, 1.19 to 1.44 m up) and on the spike (29 vertices at the left hip, 40 cm from the hips'
line where their flesh reaches 21). Whether the next run passes is `phase4_test.bat`'s to say.

*T1* (`polysmith\body\takein.py`, `body.new`): `take_in` on the asset and in the answer; failed only by the profile.
*T2* (`body.proportions`, first in `recipe.person_principal`): moves at rest baked through `glbedit.write(rest_moves=)`
(node translations, inverse bind matrices, translation tracks); checked on the first subject: the rest written binds
within 0.0001 mm of the rest meant, a frame of the walk moves each vertex by exactly its rest move (ratio 1.000), all 43
motions kept, no rest edge longer than 1.42 times before. *T3*: `docs\START_PICTURE.md` asks for the hair up or none and
the neck and shoulders clear; `body.join_head` skips the hair and the yoke for a body clear at take-in. *T4* (`body.gate`,
`leftovers` in `polysmith\body\gate_body.py`; `body.weights`): hair left over, stretch, weights across the body,
something sticking out. *T5* (`body.roughness`, after `body.weights` in the recipe): on the first subject 21,927 faces
leather (the suit and boots), 10,354 hair, 4,123 skin, 3,590 cloth (the chest plate, the hair's light ends).

*Corrected on the way.*
- `body.join_head` was Phase 4's copy of head.join from before build 2b: it never took the body's hair off and laid no
  yoke, which is why slabs of hair still hung from the shoulders in the whole-person run (head.join itself did both).
  It now follows head.join's steps in its order, 2b's placement included.
- T1's neck: the body's own chin is the chin of a head that is replaced (on the first subject 0.076 of stature tall: made
  small under long hair), so the neck is judged where a true-size head's chin will come (0.1325 of stature under the
  body's own crown, which 2b holds the new crown to). The body's own chin and head are said only.
- T2 is planned, moved and measured again (up to three rounds): a shoulder top rises only by its weights' share of the
  joint's move (1.48 cm for 1.9).
- T4, the spike: it is not made by posing. It is a blade in the generated mesh (one piece with the body), standing out
  at rest and carried 0.35 by the left forearm, so every arm motion swings it. The plan's stretch measure does not see it
  (its 99.5th percentile is 1.54 in the deep squat; limit 2.5), and the plan's "small stiff pieces" find nothing on this
  body (it is one welded piece). Added: *sticking out* (a vertex past 1.6 times its bone's usual reach and 6 cm more;
  only the blade is found on the first subject) and *weights across the body* (on a bone more than 4 links from the
  vertex's main bone: 218 vertices, the hip carried by the left forearm; `body.weights` drops them). The blade itself
  stays until the mesh is mended; Polysmith does not cut it off on its own.
- The correctives' helper turn was held to 90 degrees; the left knee's rule asks 120 at the deep squat's 135, and held
  to 90 it folded the knee's front (120 edges past 2.5 times their length in the deep squat; 35 at 150). Now 150, in
  `polysmith\body\correctives.py` and `gate\polysmith_correctives.gd` (the person's clips take it when
  `body.correctives` runs again).
- T5's leather is "dark and little saturated": right for this subject's suit; a dark cotton would be called leather too.
  A mark or `regions` overrides it.

*The owner's run (14:57, `person_p4test_4`).* Every stage made, the new ones included; `body.join_head` now takes 2,884
faces of hair off the front and lays the yoke. `body.gate` fails by name on three: the hair left behind the shoulders
(2,199 faces, 6.4%, 1.18 to 1.37 m up: head.join keeps hair where it is the only surface, behind), weights across the
body (259) and the blade at the left hip (116 vertices). The weights came back because `body.weights` dropped the far
bone of each vertex's own main bone, so the blade (mostly forearm) lost its hips instead, and the smoothing spread the
forearm back out. Fixed: each patch of such vertices keeps the bones near the one its edge follows (the hips), and the
check runs again after the smoothing; on that run's file 259 become 0 and the blade's 116 vertices all follow the hips.
The blade and the hair behind still fail, as the build means them to, until they are mended.
*Not tested:* the engine and Blender with that fix; a body that arrives clear (none on hand).


#### Build G · The gate keeps itself honest

- **G1.** Every defect a look names gets a measurement in the same build, so the same defect cannot pass the numbers
  twice.
- **G2.** The portrait (or the target's own render) beside each engine still, in the same framing.
- **G3.** Two fixed figures in `test_all.bat`: one known good (a CC0 library body and head) that must pass, one made
  wrong on purpose (a long neck, a bare patch of scalp) that must fail.
- **G4.** Weight said per tier: the joined head is 13 surfaces, 12 pictures and 169 MB of texture uncompressed in a
  51 MB file; a starting budget for a principal head of 6 surfaces and 64 MB, the eye's and the mouth's parts on one
  sheet.

### Build F (2026-12-12): the whole person, finished

Cut after a review of every lane's newest engine stills: the head's faults, skin 8b to 8e, the body's surface and
shoulders, Phase 6, the engine kit, hair, and the first whole-person run, with one .bat for the owner at the end.
It is its own file: `docs\BUILD_FINISH.md`. Its Done notes go under each phase it touches and under this heading.

**R0, usable now** (the shared helpers; each one's inputs stay as written here; example calls in `docs\GATE.md`):

- *Usable now (2026-12-12 16:20):* the fixtures, `tests\fixtures\look\` with `README.md` (one line each: the fault, the
  check it must fail, the lane). Add your own lane's fixtures there with a line each.
- *Usable now (2026-12-12 16:20):* R0.2, `polysmith\look\picture.py`: `picture.check(still)` (black and clipped white
  inside the subject's outline, fails by name over 5% black or 2% clipped white), `picture.judge_run(run_folder)` (every
  still of a gate run, and its grey card when the run drew one; writes `picture.json`), `picture.card(still, card_box,
  patch_box)`. `polysmith\look.py` became the package `polysmith\look\` (its `__init__.py`, moved, unchanged in use).
- *Usable now (2026-12-12 16:45):* R0.6's shared measure, `polysmith\look\texels.py`: `texels.part_report(glb, mesh=,
  material=, metres_per_unit=, exclude=)` (any mesh part: its footprint on its sheet, each texel's size in mm from the
  part itself, hard colour edges over 20 mm on skin and unpainted texels, failing by name; `out_dir=` draws the failing
  chains), `texels.hard_edges(picture, mm_per_px, mask=, exclude=)`, `texels.unpainted(picture, footprint)`,
  `texels.tone(a, b, mask_a, mask_b)` (one tone, two places). Judged on sheets, not stills: on a still the light's own
  shading steps as hard as a seam. The head's sheet fails it at the temples (73 mm) and down the neck (162 mm); the
  hands' sheet has 34% of its footprint unpainted. `exclude` is the lanes' own (eye openings, brows, lips).
- *Usable now (2026-12-12 17:05):* R0.1's clock, `polysmith\log.py` (two small additions): `log.local_now()` (this
  computer's local time whichever shell asks: a shell whose clock says UTC reads the offset the Windows side keeps in
  `local\clock.json`) names every run (`log.Run`) and every gate run made by `gate.run`, the Skin, Performance and
  Person sets; use it for any stamp you write. `log.parent_run()`: the run that started this one (finish_test hands its
  id down as `POLYSMITH_PARENT_RUN`); every `log.Run` writes it as `parent` in its command.json.
- *Usable now (2026-12-12 17:10):* R0.3, the one way of drawing: `polysmith\export_kits\godot\polysmith_look_scene.gd`
  (`setup`, `light`, `dress`, `load_dressed`, `face_frame`, `look`, `card_still`) and its one file of light presets
  `polysmith_look_presets.json` (`kit`, `neutral_studio`, `skin_soft`, `backlit`), in the kit, so the kit's own test
  project and the gate draw the same picture; `gate.light_preset(name)` gives a preset as a dictionary. Every preset's
  grey card was drawn in the engine and set to read middle grey (`look.card`: 119, 122 and 120 of 255; the old
  `neutral_studio` read 190, the head set's clipped white). What each lane changes to move its set: `docs\GATE.md`,
  "R0.3". `look.judge` (R0.2 and R0.6 on any gate run's folder) is an operation for anyone.

*Build R, block R0 (done 2026-12-12, through the connector on this computer; the engine drew every set named here).*
**Built.** The fixtures (`tests\fixtures\look\`, 30 crops with a line each in its `README.md`: the faults of run
20261212-055153 and the kit's and the run's best as known-good). R0.2 `polysmith\look\picture.py` (`check`,
`subject_mask`, `card`, `judge_run`). R0.6 `polysmith\look\texels.py` (`part_report`, `hard_edges`, `unpainted`,
`tone`, `units_per_metre`, `read_glb`, `part_geometry`, `srgb_to_lab`). R0.3 `polysmith\export_kits\godot\
polysmith_look_scene.gd` and `polysmith_look_presets.json` (kit, neutral_studio, skin_soft, backlit), `gate\gate_look.gd`,
`gate.light_preset`, the kit's test project drawing through it, and the operations `look.judge`, `look.card`,
`look.parity`, `look.finish_plan`, `look.finish_page` (`polysmith\ops_look.py`). The Skin, Person and Performance sets
moved onto the shared scene (`gate\gate_skin.gd`, `gate\gate_person.gd`, `gate\gate_perform.gd` and their Python), each
judging R0.2 and its card, the Skin and Person sets R0.6 on their sheets, the Person set one tone face to hands (two new
stills, `hand_left_close`, `hand_right_close`), the Performance set the jaw (`polysmith\perform\look_perform.py`).
R0.1 in `tools\finish_test.py` (sources hashed at the start and after each step, `sources.json`, the page's "the tree
changed" table, runs listed by the id handed down, gate runs only of the assets those runs touched, local time) with
`log.local_now` and `log.parent_run` in `polysmith\log.py`. R0.9 `tools\review_sheet.py`; the page opens on a sheet per
lane, the whole figure first. Tests: `tests\test_look_shared.py`, `tests\test_look_perform.py`,
`tests\test_finish_state.py` (each runs as a script through `tests\_quick.py`, so finish_test's quick steps run them).

**For the lane sessions** (`docs\GATE.md`, "R0.3", says exactly what to change): the Head set (still its own scene: the
parity test holds its front still 27.4 apart from the kit's, mean CIE76, against 0.0 for the shared scene drawn in both
projects), the Body and Hands sets, and the Hair set. The head lane's `polysmith\head\look_head.py` measures clipped
white itself; `picture.check` is the shared one, and `tests\test_look_head.py` has no script runner (finish_test runs
each test file as a script, so it passes without running a test until it has one: `tests\_quick.py`).

**What I saw in the engine.** The grey card drawn under every preset (`look.card`): before, `kit` 136, `skin_soft` 138,
`neutral_studio` 190 (the old studio light is why the head set's skin clipped to white); after setting each preset's
exposure (0.74, 0.71, 0.35), 119, 120 and 122, the skin patch beside it 178 to 195 against its 194. `look.parity` on the
packed head: the gate's project and the kit's draw the same picture (mean 0.0); its stills pass R0.2; the head is drawn
bare and bald under the kit's light (the pack's base, R2's). The Skin set through the shared scene: every close-up black
again, now failing by name (front 98%, cheek 96%, ear 100%, neck 100%), its card 120, its sheet failing R0.6 (38 mm at
the brows). The Performance set through the shared scene: every mark 98% black, failing by name. The Person set (never
drawn before): it drew, but its figure measured 3 mm tall (a skinned figure's meshes are boxed in their bind space) and
every still was a close-up of the clothes; the shared scene now boxes such a figure by its skeleton and frames the face
from the head bone when the eyes disagree. Its second draw (run 20261212-174537_person, under `kit`): the whole figure
in a T pose at 1.87 m, the face front and three-quarter clean (black 1.3% and 0.1%, no clipped white: the kit's best,
now from the Person set itself), the profile failing by name on the dark patch behind the ear (14% black, a fault of the
table), the hands' fingertips white (their sheet 34% unpainted), one tone failing by name (the hands 11 and 10 from the
face; the two hands 1.2 apart), the head turning with its hair, the walk and the sung line drawn. Its black-still fails
on the full-length, waist-up and walk stills were the figure's black clothes: black is now judged on the face's stills
only, white on all (`picture.judge_run(dark_ok=...)`). The game's own light reads the card at 107. The kit's own stills
(the last finish test's): front and three-quarter pass R0.2; the profile fails it on the same dark patch.

**What R2 should know about the black.** It is not the layered pack: every head the kit's person script dresses draws
black under a preset with several lights (skin_soft, neutral_studio, the game's), the Performance set's unpacked head
too, while the same heads draw under the kit's single shadowed key (the parity stills, the Skin set's own sweep with one
key, its ear lit from behind). Look first at the kit's skin shader with more than one light, or with a light that casts
no shadow (the fills and rims are unshadowed).

**Not run.** `finish_test.bat` and `test_all.bat` (the owner's); its plan was read through on this computer
(`look.finish_plan`: 35 steps, none skipped) and its page made again from the last run (`look.finish_page`: the sheets
lead; that run predates R0.1, so its runs are listed by time and the page says so). The quick tests ran in the Linux
shell beside the folder, not in Polysmith's environment. Nothing was sent to the card.

**Rulings.** `polysmith\look.py` became the package `polysmith\look\` (the file moved into its `__init__.py`, imports
unchanged). R0.6 is judged on sheets, not stills (on a still the light's own shading steps as hard as a seam). The teeth's
row is said, not judged: from a still the measure took the pale inner lip for teeth, the wrong tool; a file-side
measure (the teeth against the lips' line) belongs with R1.5 and R5.2. The jaw is judged by the opening's wedge and
centre (over 9 degrees or 6% fails): aa 11.5 and oh 14 fail, TH 5.5 passes. The presets' exposures were set by the card,
so the kit's own look is a little darker than before. The Person set judges under `kit`; the game's light stays as
`game_light`, for when a game's look is the question. `templates\` is not hashed (fetched data). The kit step of
`tools\finish_ops.py` ran the engine without Polysmith's child environment, so Godot's user folders went to the system drive: fixed.
Two small additions to shared files: `polysmith\log.py` (`local_now`, `parent_run`) and `polysmith\gate.py`
(`light_preset`, the run's name by `local_now`).

**Added 2026-12-13, at the hair session's report: one worker, truly** (`polysmith\jobs.py`, a small addition to a
shared file). Two workers had run side by side: at a hand-over (the code had changed) the old worker started a fresh one
while a session queuing a job started another, 0.2 s apart; both read the heartbeat before either had written one, and
from 08:03 on 2026-12-13 two lines of workers each handed over to their own successor, so jobs ran two at a time (looks
built before their cut finished, gates judging the wrong model). Now a worker holds an operating-system lock
(`local\run\worker.lock`) for its whole life: a second is refused, `ensure_worker` starts none beside a worker that holds
it even when its heartbeat is late, a worker handed over to waits for the old one to end, a heartbeat that cannot be
written is retried and never stops the worker's beating, and a refused replace on Windows is tried again. Seen on this
computer: the next worker took the lock and ran its job alone. `tests\test_worker_lock.py` (a second worker refused, the
handed-over one waits). The hair session's stray stage folders from that window are still on disk, as it left them.

**Faults seen in others' files** (not changed): `store.now()` stamps by the shell's own clock (UTC from a Linux shell);
`tools\sweep.py` finds words from this computer's settings in `docs\BUILD_PLAN.md`, `docs\SKIN.md`,
`docs\START_PICTURE.md`, `polysmith\hair\cards.py`, `polysmith\ops_skin.py`, `polysmith\skin\common.py`,
`polysmith\web\`, an attribution line in `tests\test_phase0.py` and a path in `tests\test_phase1.py` (none in R0's files).

*Done note (2026-12-12, unattended, on the processor only: this session could not run Blender, the engine or the
graphics card).* Blocks A to G built in order, F cut short to leave G its time; H not started. Every block's quick tests
pass on the processor (`tests\test_buildf_head.py`, `_skin.py`, `_body.py`, `_kit.py`, `_hair.py`, `tests\test_phase6.py`),
and so do the older `test_phase0`, `_phase2_skull`, `_phase3`, `_phase4`, `_phase8` and `test_figures`; `test_phase1` and
`_phase5` could not read their models from the processor (they live in another program's folder) and were not run. The
new tests are in `test_all.bat` too. The notes under Phases 2, 3, 4, 6 and 8 say what each
block did and what it did not.
- **E, the engine kit** (`polysmith\export_kits\godot\`, `docs\KIT.md`, section 9.2): skin, iris, cornea and hair shaders;
  `polysmith_person.gd` sets a person up from its file alone (shaders from the extras, the hair hung on the head bone
  with its spring bones, the correctives, living eyes, wrinkles by the shapes' weights, `set_state`, `set_makeup`,
  `play_performance`); `polysmith_player.gd`, `polysmith_sway.gd`, `polysmith_eyes_alive.gd`, `polysmith_glb.gd`; a
  plain-material preset; the kit's own test project. The Skin set draws a packed head with the kit; the Performance set
  plays with the kit's player. Checked on the processor against what Polysmith writes (`tests\test_buildf_kit.py`); not
  run in the engine: a script error there is possible and is the first thing the page would show.
- **G** : `recipe.person_principal` (G1, under Phase 4), `person.deliver`, and `finish_test.bat` (`tools\finish_test.py`,
  `tools\finish_ops.py`): one double-click runs the quick tests, the first subject's head on both templates (builds 2b
  and 2d in the engine), the skin to the Skin set with the kit, the sung line and its set, the first subject's hair,
  Phase 4's test (build 4b), the person delivered, the kit's own project, the body by Blender's remesh, then the hair of
  the other three subjects; it goes on past failures, sends nothing to the card, and ends with
  `local\run\finish_test_last.html`. Read through once against every operation it calls; its plan and its page were run
  on the processor (the page from older gate runs). The run itself has not happened.
- **What has not run anywhere:** Blender (body remesh, hair tiles), the engine (every set, the kit), MediaPipe (film,
  lids from a new portrait), the second template's chain, G2's walk, head turn and hand beside the face.
- **Continued the same morning, at the owner's word (the optional parts too):** F2 (the hairline's strips; the portrait
  as witness at the temples; fewer strips while the overdraw estimate is over its limit), the crown held over thick
  hair (the curl subject's drop 5.8 mm to 4.6), F4's ringlet tile rendered in Blender (wired; Blender not run here),
  F5 (`hair.route` strand first for a principal person, in `recipe.hair`; finish_test now runs `recipe.hair` on all four
  subjects), C3's funnel measure and `body.yoke` (0.89 to 0.64 on the first subject; in the recipe after the join),
  G2's Person set and H4's cast sheet in the engine (`person.gate`, `person.cast`, `gate\gate_person.gd`; written, not
  run), H2 (`recipe.person_crowd`, run here for two people: 9.4 MB each), H3 (`costume.new`, `costume.wear`, run here
  with a test outfit; a patent close to it is in the ledger: US 10,762,682 B2, to be read before any commercial use),
  K18 (the lacrimal line and the eye blend in the head's file). On the processor the wavy subject now passes every
  number (bare against the portrait 0.138) and the braided subject's hairline bare is 0.032; the first subject's
  numbers did not finish inside the processor's time. *Not built:* H1 (a head from three views) and K9 (the sides):
  both need the picture model on the graphics card, which this session cannot reach and finish_test does not send
  to; D5's fitting of a body's rotations to the shared layout; F3's parting seam (not seen in Polysmith's own pictures);
  a hand beside the face in the Person set. The delivered first subject carries 520 MB of pictures uncompressed,
  over the Person set's starting 512: a ruling for the owner.
- **Rulings taken:** B's and C's operations live in new sibling modules (`ops_skin_layers.py`, `ops_body_surface.py`,
  `ops_person.py`) so other sessions' files are not edited at once; the principal tier's texture budget is 256 MB (the
  owner, 2026-12-12); the processor's own runs are stamped by its clock (UTC), so two test hair assets made there had their
  created time set to this computer's local time.

### Build R (2026-12-12): the look holds

Cut after the first full run of `finish_test.bat` and a read of its stills: most sets passed their measurements while
their stills were plainly wrong. The gate first (it must fail what the eye fails), then the head, skin, body, hair and
the whole person at their sources, each block's session reading the engine's stills of its own change. It is its own
file: `docs\BUILD_REFINE.md`. Its Done notes go under each phase it touches and under this heading.

**Done note, block R1 · the head is the portrait (2026-12-12).** Built through Polysmith's own connector on the owner's
computer, every change drawn by the engine and its stills read beside the portrait. **"Done when" is not met: the head
does not yet read as the portrait on either template.** It is nearer than the first run's on the first template.

*What was built.* (1) R1's share of R0, in the head's own lane (`polysmith/head/look_head.py`, wired into `head.gate`;
`head.judge` judges any run or folder of stills again without drawing): R0.2 clipped white and black on the skin; R0.4
the outline's overlap, four proportions, forehead, lips and cheek colour in CIELAB against the cheek, the band round each
eye; R0.5 the iris found in the pixels (across and down its opening, the two eyes and the portrait's, its chroma, the
white shown); R0.6 hard colour steps on the skin over 20 mm. The shared helpers in `polysmith/look/` did not exist when
these were written: fold them in there. On the first run's stills (`20261212-060930_head`) every named fault but the
turned eye fails by name (white 6 to 12%, the dark rings 13 to 22 units, the narrow face -10%, the outline 84%, the
patches); the turned eye fails by name on the second template's stills. The kit's own best stills pass R0.2 and the
rings, and fail the shape, the staring eyes and a patch, as their pictures do. Fixtures: `tests/fixtures/look/head_*_bad.png`
and `head_nose_bridge_kit_good.png`; tests: `tests/test_look_head.py` (synthetic, known answers; not run here: pytest is
not in this shell). (2) R1.6: the second template's stop in `head.fit` had already been cured by a later edit
(`under_hair._face_part`); no other place names a template's face part; the second template now runs to the gate. Its
made sockets came out through the skin (black shards); `fit.put_back_inside` puts any socket vertex not 1.5 mm behind the
fitted skin back to 2 mm behind it (273 mouth and 42 eye-socket vertices moved); **the shards are still there**, so they
are not only those shells. (3) R1.1, the focal-length guess tested first: it is not the cause. The generated model is
itself long and narrow (its own landmarks from the front with no perspective: width to height 0.73, jaw to cheek 0.46,
against the portrait's 0.85 and 0.75), and the portrait-first camera's fit error barely moves with its distance (0.0237 of
the eye distance at the best, about 820 mm; 0.0245 with no perspective; 0.0285 at 3 eye distances). Built instead
(`polysmith/head/fit_portrait.py`, `head.fit route: portrait`, the default; `route: target` keeps the old fit): the camera
and the template's identity shapes fitted to the portrait's points with a mirror prior, the generated model moved across
the view to the portrait's proportions (median 8 mm, at most 30 mm), depth kept, the wrap's two freest steps left out.
The fitted clay head is fuller in the cheeks and jaw and no longer gaunt. (4) R1.3: the lids' edges coloured from the skin
beside them (no liner or lashes left on them); the eye occlusion lighter. The black ring is gone from the stills. (5) R1.4:
the portrait's weight feathered over 15 mm, a broad base skin from what the portrait sees as skin, the bare scalp and the
side rule's flat fills taking it (the scalp no longer carries the generated hair's colour). (6) R1.5, part: the nostrils'
inside dark and matt. (7) The light: `head.gate` draws under the engine kit's own presets (`kit`, the default); the
clipping to white is gone. (8) A shared fix (`polysmith/jobs.py`, a small addition): a worker hands a waiting job to a
fresh worker when Polysmith's code has changed since it started (new operations were refused, edits ran stale).

*What the stills show now* (`local\run\review_20261212\head_r1.jpg`; runs `head_subject1 20261212-164717_head`,
`head_subject1_mh 20261212-165755_head`). First template: lit like the kit, no clipped skin, no black ring, the scalp
bare; the face fuller but still not hers: older and harder, the eyes small and staring with too much white, bare of the
portrait's make-up; the lips smeared dark at the corners, worst on the shut-lip shape, the jaw pulled to one side in the
open mouth; the nostrils dark blobs; hard-edged patches still on the cheek, jaw and neck in the profile and three-quarter
(the portrait's hair edges projected onto the sides); a torn patch at the right brow's tail. Second template: a rounder,
softer face nearer the portrait's under the kit's light, but black and pale shards under both eyes and round the mouth, a
grey patch over the lip, one eye turned and set higher, the blinks not closing (`eyeBlink_L`, `eyeBlink_R`), folds.
Numbers on the newest runs: skin clipped 0% (was 6 to 12%); rings pass; outline 86 to 88%; width to height -9 to -10%.

*Not run or not built.* R1.2 (three views from the edit ability): not started. R1.5's mouth: the lip corners' one source
of colour, the teeth's row and the mouth shapes kept symmetric: not built. The eyes from the still (R1.3's last part):
not built. `finish_test.bat`, `test_all.bat`, `pytest`: not run (the owner runs them).

*Rulings taken.* The portrait leads the shape and the generated model gives depth only, by default; the old route stays.
The head set draws under the kit's light by name; the gate's own presets were not retuned. The iris's "grey" is judged on
its own pixels (a disc of the opening counted the white and failed a coloured iris); what reads as grey irises in the
stills is the staring eye, so that has its own number. Liner and lashes leave the lids; make-up is the skin lane's layer.

*Faults found, for the owner and other sessions.* (a) The proportions from MediaPipe's outline move with the light: the
same head measured width to height 0.93 under the gate's old preset and 0.77 under the kit's. R0 should measure the
outline on an unlit or flat still (for R0.4). (b) `docs/START_PICTURE.md` line 45 and other files trip `tools\sweep.py`
on words from local settings; none are R1's. (c) The R0 session is writing fixtures into the same `tests\fixtures\look\`;
R1's are prefixed `head_` with `_bad`/`_good`. (d) Widening the face moves the head's frame for the hair lane (R4): hair
shells made on the old fit may meet the new cheeks.

*What I would try next.* First the second template's shards: draw its parts alone (the gate's `parts\` stills) to name
the piece that shows, then hold it inside the skin. Then the side patches at their source: a skin mask of the portrait
(the Studio's `cutout --person skin` as an optional witness, else the colour model) so its hair edges are never
projected. Then the mouth (R1.5), then the eyes from the still with the iris sized to fill the portrait's share of the
opening, then R1.2's three views when the card is free.

*Second pass (2026-12-13, the owner asked to finish R1).* Built and drawn again: the portrait pinned to the head before
the bake; the blend by two bands of detail; the lips' inner edge from the lip beside it; a greyer white of the eye;
symmetric mouth shapes (the open jaw no longer pulls to one side: seen); one sharp, softly filtered shadow cascade in the
head set (the nose's stair-stepped shadow on the cheek was the 50 mm "patch" R0.6 found); the nostrils' dark kept to
what faces down (the first try darkened a spot on the cheek beside the wing; narrowed, a smaller dark spot there remains and its source is not yet traced). The worker's hand-over now
lets its lock go first (a fresh worker had waited 30 s for a lock the old process still held, and left, so nothing ran).
Second template: holding its lids and inner lips loose did not end the shards; a thin-plate warp before the wrap tore its
mouth open and was taken out. Drawn alone (`parts\blink__Head_Skin.png`), its **skin itself** tears round both lids and
at the mouth's corners, and its made eye sockets show black in front of the eyeballs: the fault is in the second
template's made sockets and lids against a large wrap (`polysmith/head/template_mh.py`), not in the colour.
**Still not met:** neither head reads as the portrait. The first template's lips read swollen and dark on the shut-lip
shape, the lower lip's edge ragged, streaks at the right temple from the portrait's hair, the eyes small and bare beside her made-up eyes, the outline 88% and the face -10% narrow by MediaPipe's outline
under the kit's light; the second template is broken round the eyes and mouth. Next: rebuild the second template's eye
sockets and lid rims from its own eyeballs after the fit (the first template's way), then the lips' fullness on the
mouth shapes, then the make-up layer (R2) for the eyes, then R1.2.

*Third pass (2026-12-13, afternoon).* Built and drawn: R1.2 (`head.views`: both three-quarters and a profile made from
the portrait on the card, about 30 s each; `head.fit` fits the identity shapes to the portrait and the views together,
each with its own camera, and takes the depth from that fit: the first subject's landmark error fell from 0.09 to 0.04);
the outline's points hold the face's width and the portrait's points weigh four times the surface (the lid and inner-lip
rings excepted); the lips' inner line placed where the portrait has it (the mouth had sat 12% low); the teeth never
larger than the template's; the iris's colour strengthened (its chroma now passes); a darker white of the eye; the
nostrils' dark kept to their own points; turned views judged on hue, not on lightness against a cheek in shadow. The
second template: its made pieces rebuilt after the fit (the teeth moved back as one piece, the mouth bag and eye cups made
again), its eyeballs placed against their own landmark rings and kept behind the skin, `head.eyes` pushing out only the
lid vertices inside the opening, and the skin round its eyes held to the template's own shape.
**Where it stands (runs `head_subject1 20261213-145311_head`, `head_subject1_mh 20261213-143100_head`).** First
template: 10 fails, down from 29 on the first run's stills; skin clipping, the black ring, the proportions, nose to lip,
lip to chin, the irises' colour and the eye band pass; outline at 90%, on the line. Still failing: hard colour steps on the
three-quarters and profile (the portrait's edge on the face's sides), the left eye's white (34%), the forehead's colour in
the eyes' close-up, and the head on its body (head 0.148 of stature against 0.145, the eye line low, the collar). Seen and
not yet measured: the nostrils read dark and open, a small dark spot beside the right wing (not the bake's nostril shade:
it stayed when that was narrowed, so likely a pit in the nose base's blend), the lips smeared on the shut-lip shape.
Second template: the black shards and the teeth are gone and the face reads softer and nearer the portrait, but **its eyes
are not right**: a skin dome round the left eye in every shape, both eyes nearly shut at rest, the irises misaligned. The
dome is in the fit itself (`91_head_fit`, clay), so it is the second template's lids and eye region under a wrap without
identity shapes, not the colour. **Done when is not met on the second template.**
*For the other sessions.* Every `head.fit` to `head.gate` chain of this block adds stages to `head_subject1`; a
`skin.new` started while one runs takes a fitted but unfinished head (R2's asset 9). Skin runs should name the head's
stage, or wait for the head's chain.
*Next, if R1 goes on.* The second template's eye region: fit its lids to the portrait's eye contour only after its ball is
seated (or give it a small set of made identity shapes for the eyes); the nose base's blend edge on the first; the side
patches at the source (a portrait skin mask: the Studio's cut-out as an optional witness).

**Done note, block R3 · the body, its shoulders and hands (2026-12-12).** Built through Polysmith's own connector on the
owner's computer; every change drawn by the engine and its stills read. **"Done when" is not met**: the first subject's
body fails the Body set (the collar still reads as a shelf, the surface is faceted, clipped white under the set's light)
and the Hands set (the backs of the hands clipped by the set's light; a pale wedge left on the left palm), and it was
not drawn after a remesh that works: the remesh route now runs but the engine draws its body as fragments.

*What was built.* (1) The body lane's R0 numbers (`polysmith/body/look_body.py`, run after the engine in `body.gate`
and `hands.gate`, every number in `r0.json`): R0.8 the collar's rim against the body by eight sectors, its roughness
against the clothing beside it, a collar on one flat texel; torn edges that can be seen (open, not covered within 4 mm,
not a seam, not inside the neck); the hips' drop in the squat and the sit with the feet on the floor, from the engine's
own bone positions (`gate_body.gd` now reports them per still); a carried crouch's and sit's drop against the source
file; worn pieces left out of the flap measure. R0.6's hands: unpainted texels and one tone under each hand's faces;
near-white patches and left against right on the palm stills. R0.2 uses the R0 session's `polysmith/look/picture.check`.
The R0 session's helpers existed by then for R0.2 only; the collar, torn-edge, hips and hands measures are this lane's
and can be folded into `polysmith/look/` later (its `texels.unpainted` counts only exact fill colours and passes the old
hands, whose patches are near white, not pure). On the old files and stills every named fault fails by name
(`tests/test_buildr_body.py`, fixtures `body_r3_shoulders.npz`, `body_r3_hips_ungrounded.json`, and the R0 session's
`hands_white_palm.png`): the yoke's rim 5 to 9 mm off (worst sector 16), one flat texel; 2.7 to 4.2 m of open edge seen;
the squat's and sit's hips not dropping and the feet 54 and 34 cm off the floor; 57 to 62% of each hand's picture
unpainted, 26 to 35% of each palm near white. (2) `body.mend` (`polysmith/body/mend.py`, `polysmith/ops_body_mend.py`, in
the recipe after `body.yoke`): R3.7 the hip piece the gate called a flap is a worn pouch or sheath on the belt (one piece
with the body, 29 vertices sticking out, 5 cm): made rigid on Hips and marked on the asset; R3.3 the body's own hair left
after the join, grown from its take-in colour across its lighter ends (lavender, grey, white), laid flat as a membrane
and coloured from the clothing's own dark (4,312 faces); R3.4 holes at the chest and armpits closed (9 loops); R3.2 the
collar's rim met to the body's cut (both lines brought onto one, stitched by a strip of faces) and dressed in the
clothing's picture and a `*_collar` material. (3) `hands.paint` (R3.5, after `skin.body`): unpainted and far-too-light
texels filled from each hand's own skin, the sheet padded round the footprints, both hands moved onto the head's tone
(skin.layers' numbers): unpainted 57 and 62% to 0.6 and 0.1%, left to right 0.3 apart. (4) R3.6: the squat and the sit
drawn with the hips brought down so the feet stay on the floor (hips drop 0.72 and 0.46 of the leg); the carried
crouch and sit keep their source's drop (0.59, 0.45). (5) R3.4's remesh fault: `body_prims` finds `Body.006`;
`blender/body_surface.py` frees the names it needs, keeps the hands out of the remesh whole, tries the voxel size up to
the budget and turns the faces out. (6) R3.1: `body.start_picture` says the rule against the take-in and made the body's
start picture from the character's own (one picture.edit job through the card lock, 37 s): hair in a bun, neck and
shoulders clear, arms away (beside the asset under `start_picture\`; it also turned the hair
black and dropped the holster's gun). `generate.model` made a body from it (TRELLIS.2, 280 s, a test-only asset, not rigged). Seen from three-quarters: the shoulders and the front
of the neck clear, but the bun came out as a tail lying down the back of the neck, and the arms close to the sides; it
is made at 1 m and not yet sized, tidied, rigged or given motions.

*What the stills show* (`local\run\review_20261212\body_r3.jpg`; the newest Body and Hands runs of the third
person made in this block). The hair flaps are gone from the back and the armpits; the chest plate is kept; no torn holes;
the hip piece moves with the hips. The squat and the sit read: hips down, feet on the floor. The collar no longer stands
off its rim, but **it reads as a thick shelf round the neck** (a tube with a sawtooth edge where the neck meets it, a
white streak on its back from a light texel, and it flares into a ruff when the arms come forward): the rim number
passes while the still is plainly wrong, so the number is incomplete (it must also judge the collar's bulge and
thickness over the line from the neck to the rim). The chest is crumpled and faceted (48%, limit 35%). The hands are one
skin tone; the backs clip to white under the Hands set's key light (8 to 24% of each still); a pale wedge across the
left palm's finger base (3 to 4% near white); a skin-coloured band at each wrist under the sleeve and a ragged sleeve
edge (R3.5's cuff: not built). The head's skin clips in four Body stills (R0.2).

*Not built or not run.* The ring-to-ring join at mid neck on a body from the start picture: waits on that body being
made, rigged and given motions (the rigging ComfyUI was down; the source body's rig and motions came from the forge's
own chain). The cuff ring at the wrist. A working remesh: the remeshed body's weights look lost (the engine draws it as
fragments; stretch 3.7 to 4.8 in the poses) and its shape is 83% faceted: a voxel remesh of this layered generated shell
is the wrong tool for a close-up; the default route (normals and Taubin smoothing) is the one to use until the remesh
keeps the weights. `finish_test.bat`, `test_all.bat`: not run (the owner runs them).

*Rulings taken.* The collar fallback is the join's yoke laid on the body, not a new piece: its rim met and stitched to
the body's cut. Hair is taken off as a membrane (no holes) rather than dropped. A worn piece is judged by place (the belt),
colour and size, and made rigid on the bone its base hangs from. The hands take the head's tone in CIELAB, not
skin.body's pigment move. The squat and sit are grounded in the set's own poses. The first two persons made in
this block are kept as they are; the third's remeshed stage was rolled back (moved, not deleted)
so its gate draws the mended body.

*Faults in other sessions' files.* (a) `skin.body` (`polysmith/skin/body_skin.py`, `retone_body`) turns the hands'
light texels white and moved the hands further from the head (22.98 to 35.45): `hands.paint` mends after it. (b) The
gate's light presets clip the back of a lit hand and parts of the head (R0.3's). (c) `tools\sweep.py` flags
`docs\START_PICTURE.md` line 45 (not this lane's line). (d) Blender's glTF import leaves empties named after every mesh
(`Head.001` ...): the remesh route renames what it needs; the files carry the empties.

*What I would try next.* The collar's bulge as a number, then the collar fitted to the shoulders' own surface (the body
under the yoke reconstructed from the shoulders round it) instead of the join's tube; then the body from the start
picture, rigged, joined ring to ring; then the remesh's weights; then the cuff.

**Done note, block R4 · hair, R4.1 to R4.4 and R4.7 (2026-12-12).** Built through Polysmith's own connector on the owner's
computer: every change drawn by the engine (the Hair set) and its stills read beside the portrait, the groom looked at
in Blender before strips were cut from it (first and braided subjects; the wavy and curl subjects' grooms were looked at
only after their strips had been cut, a slip). **"Done when" is not met: no subject passes the Hair set, and strand
first does not yet beat the old route on the first, braided or wavy subject.** It does on the curl subject's volume (no
brim), not on its curls. Side by side, old run above new: `local\run\review_20261212\hair_r4.jpg`.

*Built.* R0.7 for the hair lane in `polysmith\hair\reads.py` (ledger `polysmith_hair_reads`), called by `hair.gate`:
the outline drawn by the shell, flat panels off the skull (width as area over length), a comb at the hairline (teeth of
one length lying parallel), a depth step, sheet edge or colour seam over the crown, a chalk head (against the subject's
own skin), and R0.2 on every still through block R0's `polysmith\look\picture.py`. On run `20261212-055153`'s files all
four subjects fail by name (`docs\HAIR.md` says which). R4.7: `person.deliver` takes the newest hair asset (by its number)
that has a finished look, bones or library stage, and logs the newer ones passed over; checked on all four heads.
R4.1: `hair.cards under: inner` (principal and film by default): a dark matt cap 1.5 mm over the scalp, 8 mm back from
the hairline, material `HairInnerCap` (matt in the gate, kept dark by `hair.look`, coloured from the strips' moved
colour); no generated surface kept but a marked braid; strips keep full width over it; tiles grown with 64 hairs a guide.
R4.2: the natural hairline for principal (uneven spacing, length, angle and width, density rising over 10 mm). R4.4:
`recipe.hair curls: groom` and `hair.cards curl: true` (crossed strips, coiled tile hairs in Blender). The flecks: in the
gate the hashed strips cast no shadow; a twin with a hard cut-out at 0.75 casts it (no flecks seen since). Also:
`hair.gate flat_skin_tone`, `hair_steps.bat groom` and `gateflat`, `tests\test_buildr_hair.py` (five checks, passing in
the shell). Lower tiers untouched (shell, comb, ringlets).

*Seen, newest runs* (`seen` written for every still): **first** (`hair_head_subject1_6`, run `20261212-181856`): no
helmet, no crack, no comb, no panels (outline by shell 0.05); reads as long strands from the side, but the strips stack
in chevrons over the crown with the dark cap showing at the very top (crown step 110 mm), her right temple is bare
(bare 0.29 against the generated model, limit 0.25), front and hairline stills clip 2.5 to 2.8% white (the head's skin).
Old route side by side is smoother and nearer the portrait's sleek look. **Braided** (`hair_head_calliope_6`,
`20261212-192449`): no comb, braid kept and swinging; too few strips (120: the overdraw allowed more) over the cap, so it
reads as a helmet with pale streaks (outline by shell 0.55), the cap covers the ears, portrait outline 0.69 (camera
error, as before). **Wavy** (`hair_head_aphrodite_6`, `20261212-192209`): the black crumpled mass is gone and the waves
read as waves at the sides, but the groom has a hole over the back of the head (the split's old scalp wedge), a bare
dark bowl from behind; overdraw 20 (limit 16) and bare 0.30 / 0.154 fail. **Curl** (`hair_head_ranch_madam_4`,
`20261212-192335`): no brim, full volume close to the portrait's outline from the side, but it reads as tousled straight
strips: the coils are too small in the tile to show at strip size; portrait outline 0.66 (old 0.67); hard striped strip
shadows across the face (the scissor twin: no flecks, but stark). All new runs fail the crown step (58 to 138 mm): layered
strips over the crown, which the eye sees too. The three heads without skin are drawn flat in the split's measured skin
tone (said in each run's notes); it reads darker than their portraits.

*Not done or not run.* R4.3's continuous crown (strips still stack; no parting line from a mark was tried); R4.5 and R4.6
(not this block); the first subject's crack is not traced to its file (no depth step, open edge, seam, winding or normal
split): it is engine-side and gone with the shell, and no read fails it on the old still. No `finish_test.bat` or
`test_all.bat`. The curl subject's tiles took over 17 minutes at 12 points a turn: cut to 8 a turn and 40 hairs a guide
for curls, not yet re-run.

*Rulings.* A marked braid is a solid lock and stays (the only generated surface kept). The cap lies at 1.5 mm, under
every strip (6 mm hid the strips' lower halves; 0.25 mm fought the skin for depth and the scalp showed through). Chalk
is judged against the subject's own skin (all three heads carry one template colour, L 84, that passed a white test).
The crown reads judge strips too: their steps are what the eye sees. The first subject's run D reused run C's Blender
tiles: the tile strands were byte-identical (logged in `local\tmp\r4\log.txt`).

*Faults in other sessions' files.* (a) `local\run\review_20261212\hair_wavy.jpg` holds the braided subject's stills and
`hair_braided.jpg` the wavy subject's (R0's sheet tool). (b) The first subject's head changed under the hair between my
runs (R1's head chain): not a hair fault. (c) The scalp/cap covers the braided subject's ears and the wavy subject's
scalp has a wedge missing: both come from `hair.split`'s scalp (mine) and R1's `under_hair.py` colour; the split is the
next fix. (d) The kit's hair shader (`polysmith\export_kits\`) should cast the strips' shadows the same way (not edited).

*Continued the same evening, the owner's items 1 and 2* (he raised the overdraw limit to 22 for this hair).
**Item 2, the scalp grows hair:** the scalp was already the fitted cranium on all four, but a strand died within 6 mm of
starting wherever the generated model had no hair surface (open at the back, or hair painted as skin): the first subject
grew 1,263 strands from 6,000 seeds and 40% of its scalp had no strand within 6 mm; the wavy subject's back was 47% bare.
`hair.strands` now treats an 8 mm layer over the scalp as hair (`strands.SCALP_LAYER_MM`): 5,946 and 5,489 strands grow
from the scalp, and no part of either scalp is left without a strand (0.0% and 0.2%; groom seen in Blender before
cutting, both). **Item 1, the groom baked onto the cap:** the inner cap has its own texture layout (`geom.bake.unwrap`)
and each texel draws the nearest strand's hair line along its direction (`cards.bake_groom`; 99% of texels under a
strand); `hair.look` moves it to the portrait's colour. Engine stills: first subject (run `20261212-211010`) the back of
the head covered, the dark patch on the crown gone, crown step 110 to 97 mm, bare 0.29 to 0.28, overdraw 19; still strip
ends stepping over the front of the crown and a bare temple (hair that lies over the temple from the parting, not hair
that grows there). Wavy subject (`20261212-211821`) the bare bowl at the back gone, bare against the generated model 0.30
to 0.24 (passes), overdraw 20 (passes at 22), crown step 58 to 46 mm; fails left: bare against the portrait 0.154 (limit
0.15), outline by shell 0.16 (top front), the crown step; a tangle of short strips over her jaw. The braided and curl
subjects were not run again.

*Continued 2026-12-13, the owner's items 3 and 4.* **Layers** (`cards.LAYERS`, `ROOT_FADE`, set by `hair.cards` over the
inner cap): every strip's root narrows to a fifth of its width over its first 15% (an alpha fade was tried first and
dithered into a sandy speckle under the hashed cut-out: run `20261213-001323`); a base layer of 37 to 47 wide strips
(24 to 14 mm) lying flat 1 mm over the scalp along the roots' flow on the densest tile; 35 to 37 flyaways (2.5 mm, alpha
0.7) a little off the outline on the sparsest. **Curls** (`hair.cards curl`): the tiles' coils 0.35 of a tile wide, 5
turns; every curl strip's spine wound round its path (7 mm, 40 mm pitch). **Shadows**: the hair set's lights blur 2.0
and the strips' shadow twin cuts at 0.9. **Tiles carried over**: a re-cut whose tile strands are byte-identical to the
last cut's takes its rendered tiles (said in the result). Newest engine runs, all four fail the Hair set still, side by
side with the first run in `local\run\review_20261213\hair_r4_layers.jpg`: **first** (`20261213-012052`) the stepping
blocks over the front of the crown gone, smooth from the hairline back, no root speckle; bands of strips behind the crown
(crown step 96 mm), the bare temple (0.275), the head's clipped white (2.5 to 2.9%). **Braided** (`20261213-012629`)
still a streaky helmet: 120 strips over the cap, the cap draws 0.60 of the outline. **Wavy** (`20261213-012336`) covered
all round, waves, no black mass; bare 0.251 (limit 0.25), outline by cap 0.157, crown step 45 mm; the jaw tangle stays.
**Curl** (`20261213-013118`) reads as curly hair for the first time: coils, a bumpy outline, full volume; from behind
the wound strips read as zigzag ribbons; portrait outline 0.68, crown step 156 mm (the wound strips' own depth steps);
striped shadows softer, not gone. Against the original route: wavy and curl now clearly better, first now comparable or
better (strands, not a helmet), braided not yet.

*What I would try next.* Fewer, wider strips nearest the scalp laid flat along the flow as an underlayer over the crown
(one continuous surface, R4.3), then the groom's strips over them; scalp from a fitted hairline (temples, nape) rather
than colour, which fixes the wavy hole and the bare temples; coils at a size that reads (radius 0.35 of a tile); the
overdraw budget said honestly: the wavy hair needs 20 layers as built.

*Continued 2026-12-13, what was left (the owner's word: "finish what is left").* **Temple drape and nape curtain**
(`cards.temple_drape`, `where`): strips from the scalp's edge lying 1 to 2 mm over the skin, at the temples down and
back where the generated model has hair within 20 mm, at the nape straight down while it has hair behind (15 mm
sideways, 120 mm back), roots spaced in a straight line (the zigzag hairline had bunched 90 "8 mm apart" and taken the
overdraw from 22 to 30), 12 to 9 mm wide (at 9 the skin showed between them in stripes). **Base layer** lifted to 2.1
mm: at 1.0 all of it lay under the inner cap and none was seen (the back of the first subject did not change at all).
**Coils** resampled to six spine points a turn (a turn had two, so the strips drew zigzags); about twice the curl
strips' triangles (28k in all). **Jaw**: a rule leaving out strips that bend over 150 degrees below the jaw took the
wavy subject's clump away and the swept lock with it (bare 0.23 to 0.40, six fails instead of one: run
`20261213-034700`), so it is off by default (`hair.cards jaw_knots_deg`) and that cut was put back. **Tiles carried
over** from any earlier cut with the same strands, newest first. Final engine runs, side by side with the original
route in `local\run\review_20261213\hair_r4_finish.jpg`: **first** (`20261213-033448`) back mostly covered (bare from
behind 0.27 to 0.17), crown smoother; temples still bare (front 0.27, limit 0.25), crown step 132 mm, the head's clipped
white. **Braided** (`20261213-031737`) 161 strips (was 141) read along the pull-back, now better than the old helmet;
the cap still draws 0.57 of the top-front outline, overdraw 23. **Wavy** (`20261213-035007`) as before: one fail, crown
step 66 mm; the jaw clump stays. **Curl** (`20261213-033642`) coils read round, ringlets from behind; portrait outline
0.65, crown step 158 mm. Against the original route all four are now better; none passes the Hair set.

*Continued 2026-12-13, the crown step (the owner's word: fix it "without it hurting us in another area"; curls judged
by the coil's size).* Over the crown (`cards.CrownField`, `CROWN_*`): the strips' heights over the scalp are blurred over
30 mm and every strip is laid within 1 mm of that field (less on a slope, since the read looks straight down); the base
layer and the inner cap are raised to 1.5 and 2.5 mm under it, the cap's lift smoothed on the welded cap (smoothed per
chart it cracked at the seams). Strips move only when their geometry is built, so their tiles carry over. Not for curls
(their coils are their volume: flattened, the curl subject lost its outline). The gate judges a curl cut's crown by its
coil's largest diameter (10.4 mm) and closes holes narrower than a coil (the gaps between curls). Tried and taken out:
uncrossing strips over the crown, a field one spread over the mean (crumpled the wavy cap), a cap of 8 mm on lowering
(lost the first subject's pass). Every head gated before and after, every number compared: **first** 132 to 27 mm,
passes, nothing worse but the crown colour seam (0 to 7.6 mm, limit 25); **braided** 83 to 42 mm, nothing worse;
**wavy** 66 to 64 mm, bare from the right 0.229 to 0.238 (limit 0.25), from the portrait 0.128 to 0.120; **curl** 158 to
31 mm (limit 30), nothing else changed. A fault found on the way: editing code while jobs were queued let the old and new
workers run side by side (bones and look ran before their cut, two stages took one number); for block R0.

**Done note, block R2 · skin (2026-12-13).** Built through Polysmith's own connector on the owner's computer; every change
drawn by the engine (the Skin set and `skin.gate`'s probes) and its stills read at full size beside the portrait.
**"Done when" is not met:** the Skin set's every still is a picture (R0.2 passes on all of them; the black pack is gone)
and the made-up and bare faces were both drawn and read, but the set still fails two of its own numbers (the ear's red
lines, face to hand 9.2 apart under one light) and R0.6's hard edges on the head's sheet, and **the made-up head does not
yet read as the portrait.** What is missing is mostly the head's: the face long from nose to lip (+13%), the eyes small
and staring (white on 22 to 27% of each opening against the portrait's 1 to 4%), the outline 88% (head.judge on the
Skin set's front still). The skin's share: the eye make-up is lighter and less smoky than the portrait's deep plum, the
lips 14.6 from the portrait's colour (limit 14), brows thinner and lighter (the brow is the base's), and the bare face's
lips take the skin's colour (K11's old bare, not built here).

*The black pack's cause, in one sentence.* The kit's skin shader set the engine's transmittance depth to the depth times
the thin picture, zero over most of the face, and Godot's skin transmittance divides by it, so under any light without
shadows (the `skin_soft` preset's fill and rim) every skin pixel was not-a-number and drew black; the kit's own studio
light has one shadowed light, which is why the kit's project drew the same file well.

*Found how.* `skin.gate` gained a probe (`probe`, `probe_views`): the packed head drawn with each shader input switched
off in turn, each still judged by R0.2, the asset's gate record left alone. Under `kit` every variant drew well; under
`skin_soft` the pack drew 98% black as it is, 0.4% with the thin picture set white, 98% again with the depth set to 0
(the old skin asset's runs `20261213-100250_skin_probe`, `20261213-101723_skin_probe`). Fixed in the shader (the
smallest fix, for the R0 session): the depth is the material's own, the thin picture sets how much light passes through
the colour's strength. The kit's own test project was not drawn again (look.parity not run); the Skin set drew the pack
through the kit's person script under `kit` and the bare probe under the same light, nothing else in the shader moved.

*What was built.* (1) The shader fix and its test (`tests\test_buildr_skin.py`: the depth line, the black fixtures
including a new probe crop `skin_black_probe_soft.png`, the fixed cheek `good_skin_cheek_kit.png` passing, and one packed
head drawn by probe under `skin_soft` when the engine is here). (2) The Skin set under the kit's preset `kit`; the hand
beside the face framed on the whole hand (now a hand, not half sleeve and half empty); black not judged on the three
stills of the joined figure (black cloth), clipped white still is; R0's grey card and R0.2 kept. New reads in
`polysmith\skin\look_skin.py`, in the set: the ear's red lines (fail over 0.5% ridge share; the first run's fixture 1.1%),
face to hand under one light (fail over 6 CIE76; the fixture 7.1), near white for skin. (3) Make-up from the portrait
(K11): the eye make-up measured round each eye in the delit portrait (shadow, liner, under-eye: ratios per channel in
linear light and strengths) and laid with the head's own lids, its brightness held (shadow 0.22, liner 0.2 of the skin),
the liner one soft band taken toward grey; the lids' hard pale patches carried in from the skin round them on both faces;
the portrait's own lip colour where it sees the lips (`skin.layers`, `polysmith\skin\layers.py`). A texel-by-texel read
of the portrait on the sheet was tried first and failed in the stills (the portrait's lashes and irises smeared over the
lids: the head's open eyes do not lie where the portrait's do); it is kept for the lips only. (4) Shine: the rule's
roughness is now what the material draws (the kit reads the material's own roughness; the packed rule was never drawn),
lifted (forehead 0.52, nose 0.48, the rest 0.6, never under 0.4). (5) **For R3: `skin.body` is fixed at its source.** It
moved melanin and blood and left the shade, so the hands' light texels went past white; it now moves all three, eases over
the skin's edge and holds every channel below white (`retone_pixels`). On the very picture R3 saw (R3's third person's
stage 05 hands): 23.3 to 1.3 CIE76 off the head's tone (was 23 to 35), near white 0 to 0.02% (was 71% at 255).
`hands.paint` has nothing of skin.body's left to mend; its own unpainted-texel fill (the graft's white) is still needed.
(6) R2.5: `skin.weigh` and `skin.pack` weigh each picture as the card holds it (`polysmith\skin\weight.py`): the packed
head is 108.7 MB on the card (482.7 MB uncompressed: the old estimate of 203 assumed 2048 sheets; they are 3072 x 2048),
within the 256 MB ruling; each picture's size said in `weight.json`. Polysmith writes no KTX2: no encoder is in its
environment.

*What the stills show* (`local\run\review_20261213\skin_r2.jpg`; the tenth skin asset, from the head's
stage 138, runs `20261213-114431_skin` made-up and `20261213-114507_skin_probe` bare). No black anywhere, no clipped
white. Made-up: violet lid shadow and a soft violet liner along both lash lines, pink lips; the shadow paler than the
portrait's, a hard-edged darker patch on one upper lid (the base under it), the skin a satin sheen on forehead and nose.
Bare: smooth lids, no pale patches, lips the skin's colour. The ear's light through still draws thin red lines along
its folds (0.77%): a deeper transmittance (2 and 3 times, drawn by probe) fills the ear but keeps the lines; they come
from the engine reading thickness from its shadow map. The neck is one skin with the face (1.2 apart on the sheet). The
hand beside the face is 9.2 lighter and yellower than the chin under one light: the joined figure the skin asset draws
is R1's join of the old body, not a figure retoned by the fixed skin.body. Five hard colour edges remain on the head's
sheet (R0.6, 21 to 50 mm: the base's lid and mouth-corner patches).

*Not run or not built.* R2.4 (the ear) is not fixed: it needs the shadow's settings in the kit's scene (R0's) or the light
through computed in the kit's shader from the thin picture (not this block's to change). R3's newest person was not
drawn again with the fixed skin.body (that needs R3's recipe run again). K9 (the sides) not started. look.parity,
`finish_test.bat`, `test_all.bat`, pytest: not run (pytest is not in the connector's shell; the numpy parts of the new
test were run there and pass, the scipy parts were not). Skin assets 5 to 9 are this block's earlier tries, kept; 9 was
made from a head stage R1 had only just fitted and is not used.

*Rulings taken.* The Skin set draws under `kit`. Black is not judged on stills of the clothed figure. Eye make-up is
measured in the portrait and laid with the head's lids, not read texel by texel. The liner's darkness floor is 0.2 of the
skin (no black ring). The under-eye zone is measured and said, not laid (laid by the head's under-eye region it spread
grey ovals on the cheeks). A fault I made on the way: one edit to `polysmith\skin\look_skin.py` was written while my jobs
were queued (the worker handed over, as built; nothing ran out of order).

*Faults in other sessions' files.* (a) `polysmith\export_kits\godot\polysmith_person.gd` never sets the skin shader's
`transmittance_depth`; it stays at the shader's default in file units whatever the file's scale (for R0). (b) The kit's
scene draws the backlit ear with shadow-map bands and edge lines (R0). (c) R1's head (stage 138): nose to lip +13%, eyes
staring, outline 88%. (d) `docs\BUILD_PLAN.md` lines 924, 1742 and 1764 trip `tools\sweep.py` (not this block's). (e) The
joined figure shows a pale disc on the chest under the collar in `neck_join` (the body lane's).

### Build P (2026-12-13): a person passes

Cut after builds F, R and S were read against their own Done notes and the newest engine runs of every lane:
everything still open, in one place. The ground under the lanes (P0), the head on the first template (P1), the second
template's eyes (P2), the body, its shoulders and hands (P3), hair (P4), skin (P5), build S's blocks S1 and S2 (P6),
Phase 6 in the engine (P7), the whole person (P8), and Phase 7's release with the forge's queue (P9). It is its own
file: `docs\BUILD_PASS.md`. Its Done notes go at the foot of that file, with one line under each phase they touch.

*Block P0, the ground under the lanes: done 2026-12-13.* The Head set draws through the shared scene (its front still
0.2 from the kit's, was 27.4); five measures the lanes found missing, each with its fixture; the older sets' light
presets brought to the kit's own (they clipped skin facing the key); one clock; the sweep clean. Its note is at the
foot of `docs\BUILD_PASS.md`.

### What can run side by side

Phase 5 does not depend on Phases 2 to 4 and can be built in parallel after Phase 1. Phase 3's shell (R1,
R2) can start as soon as Phase 2's wrap exists. Phase 6 needs only Phase 2.

---

## 13. Research tracks (not on the critical path)

| Track | Why | State |
|---|---|---|
| Learned face rigging for any mesh (after RigAnyFace) | expressions for faces no template fits: creatures, masks | no code published; needs artist-rigged heads to train; the method is described |
| GNM Head as a third template | best anatomy | needs a naming map to ARKit and a Blender route |
| A fitted template body under generated clothing | clean body deformation everywhere | separating clothing from body is unsolved here |
| Mouth interior for non-human faces (after OmniFaceRig) | creatures that speak | no code published |
| Trained strand hair (HairLRM and others) | curls and fine hair | no code or research-only |
| Learned part segmentation | parts that move, without marks | licences of the models found were not confirmed; `mark.parts` now does most of this without them |
| Clothing as its own layer (after TERZI) | costume changes, real cloth, a clean body underneath | code only promised, no licence, a trained model. Until then: weights by match and fill, and baked cloth |
| Learned UV charts (PartUV) | few, part-shaped charts on generated meshes | code public, licence unread, and it rests on a part model that is also unread. Ours meanwhile: one chart group per marked part |
| Learned joints for parts (PAct) | doors, drawers and lids from one picture | code and weights public, licence file unread; built on TRELLIS and a part model that is unread |
| Face maps at 4K by a tuned upscaler | pore-level skin from a small bake | needs scanned face maps to train on; skin detail by rule comes first |
| Gestures from speech | bodies that talk | every model found outputs a body format this plan cannot use |
| One-pass rigged generation (AniGen, MIT) | a rig that comes with the model | built on the first TRELLIS; test on three bodies |
| Text-driven mesh repair, quad generation, texture sharpening (Kiln, Q-MAGIC, QuadGPT, TaoTex) | named in early notes | papers only, no code found |

---

## 14. Decisions

Made on 2026-12-10:

1. **The repository's licence: GPL-3.0-or-later.** Anyone may use Polysmith for anything, including paid
   work, and what it makes is theirs with no condition from this licence. The one condition is on passing
   Polysmith itself on: a changed copy that is shared must come with its source under the same licence. It
   is chosen because Polysmith is built on Blender scripts and reads and bundles GPL tools.
2. **One bone layout for every humanoid,** with a motion set of their own for each main character.
3. **ComfyUI: any.** The setup this plan was written on points at RPG_Forge's two ComfyUIs and shares its
   lock file. Nobody else needs either.

4. **Methods may be written here from published ideas,** from the paper and not from anyone's code, with a
   patent look recorded first for anything from a company's lab (section 11).

Still open:

5. **Paid GPL add-ons as reference.** Three small add-ons do steps this plan writes itself (a head wrap, an
   ARKit shape baker, a base-mesh wrap). Buying them to read is optional; nothing here depends on it.
6. **Hand-in to the forge.** First through the forge's existing hand-in door with Polysmith recorded as a
   tool; a direct operation in the forge's connector is a small forge build later.

---

## 15. How builds are cut from this plan

- One numbered build file per piece of a phase, in the same form the existing builds use: **Needs**,
  **Folders**, **Read**, **Build**, **Done when**.
- Every build ends by updating the stage's page in `docs\`, the ledger if a tool was added, and the log.
- Quick tests only, on real assets. No long suites inside a build.
- Nothing is deleted; anything replaced is moved to the backup drive.
- A fault found on the way is fixed in the same build when it can be, and written down either way.

---

## 16. Change notes

**2026-12-10, second pass.** Added after the first cut, from a further look at what was missing:

- Section 2: **marks** as a tool of their own (`mark.*`), used by hair, parts, joints, UVs, retopology, the
  collar and the gate; three optional ComfyUI abilities (`picture.delight`, `picture.segment`,
  `texture.repaint`).
- Section 4: O15 clean colour, O16 repaint, O17 joints for parts; part-first UV charts.
- Section 5: the portrait cleaned of its lighting before projection; H5b skin detail; weights by match and
  fill (B4); B5b correctives; B6b baked cloth.
- Section 7: body from a camera; gestures from speech ruled out.
- Section 9: rules that keep the look honest; correctives in the delivery contract.
- Section 11: the `patent_look` field; the rule for methods written here from published ideas.
- Section 12: Phase 0 (ledger field, section 8a of the ledger), Phase 1 (marks, fixed gate cameras), and
  Phases 2, 4, 5 and 6 each gained the pieces above.
- Section 13: five new tracks. Section 14: decision 4.

**2026-12-11, review.** Section 12 gained review builds before "What can run side by side": 2b (the head's
placement by the shoulders and the body's stature, a proportions measure, the eyes at rest), 3b (hair judged against its
target), 4b (the body measured and corrected at take-in), G (the gate's own checks). Skin became **Phase 8** the same day (five builds, 8a to 8e), taking in build 2c. Found by measuring run
`20261211-133902_head`: the neck was 5 cm long because both of the join's anchors came from the body's own head.

**2026-12-12, build F.** Section 12 gained build F (`docs\BUILD_FINISH.md`): everything between the lanes as
built and one principal person finished, found by reading the newest engine stills of every lane.

**2026-12-13, build P.** Section 12 gained build P (`docs\BUILD_PASS.md`): every "Done when" not yet met and every
line left under "Not built" or "Not run" by builds F, R and S and Phases 0, 6, 7 and 8, ordered so that one principal
person passes the Person set and Polysmith is released.
