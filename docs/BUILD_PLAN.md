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
| B2 | Join | `head.join`, `hands.graft` | head at the collar (found from the skeleton), neck reaching into the collar, tone matched. |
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
engine's own front still (the first run set the mark at 0.05); measurements pass; on the body under the game's
`grey_morning` look (made from the game's look profile into `local\gate_lights\`, never pushed).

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

### Phase 3 · The hair lab

Section 6, R1 to R10, shell first (it helps every character at once), then flow, strands and cards on the
same subject.

**Done when:** section 6's mark.

### Phase 4 · Hands, weights, the whole person

Sections 5.3 and 5.4; the rigger comparison; twist and helper bones (`body.correctives`); one baked-cloth
motion on a long garment (`body.bake_sim`); `recipe.run person_principal`.

**Done when:** section 5.4's mark.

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
