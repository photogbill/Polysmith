# The object lane (Phase 5)

Polysmith finishes a model of a thing (a prop, a building piece, a vehicle, a creature) to a tier, or makes one from a
picture, and hands on what a game takes. Section 4 of the plan; the operations live in `polysmith\ops_things.py` and
`polysmith\things_more.py`.

## The stages

| # | Operation | What it does | Runs on |
|---|---|---|---|
| O4 | `mesh.mend` | crumbs off, near pieces closed onto the body, ground under the floor taken off; a real loose part is never touched; which way is up proposed (RPG_Forge's proven mend) | numpy |
| | `mesh.straighten` | a model that leans as a whole turned upright on the plane it rests on, then at its real size on the floor; the recipe runs it by itself when measure says it leans as a whole (RPG_Forge's Straighten) | numpy |
| O3 | `mesh.tidy` | weld, scraps, real metres, on the floor, front to +Z (Phase 1) | Blender |
| O5 | `mesh.measure` | the numbers first (Phase 1) | numpy |
| O6 | `mesh.retopo` | hero tiers only: QRemeshify, QuadLoom (when installed in Polysmith's Blender), Quadriflow, Quadriflow on a voxel remesh, a decimated voxel remesh; the closest to the original at the asked size is kept | Blender |
| O7 | `mesh.uv` | the surface welded, new charts by xatlas at the tier's texel density; marked parts each keep their own charts; every map carried across exactly | numpy, xatlas |
| O8 | `mesh.bake` | every map of an earlier stage drawn onto this stage's texture coordinates by nearest surface; the normal map holds the source's shape and its own normal map, in this mesh's tangent frame (written into the file) | numpy, scipy |
| O9 | `mesh.texture_up` | the colour map through an upscale model on a ComfyUI (RPG_Forge's upscale graph), the other maps resized; optionally a CC0 material's fine detail laid under the colour | ComfyUI |
| O10 | `mesh.lod` | explicit levels by tier, each level's outline measured from six sides | meshoptimizer, else Blender |
| O11 | `mesh.collision` | the smallest box, cylinder, capsule or sphere within the tier's tolerance of the convex hull; else convex hulls; a building piece keeps a triangle mesh | numpy, CoACD |
| O13 | `gate.run` | the Thing set, now with every level side by side and the collision drawn over the model | the engine |
| O14 | `asset.export` | one .glb (levels as `<name>_LOD<n>` nodes, collision as `-convcolonly` / `-colonly` nodes), `.prov.json`, the import preset and its import script | numpy |
| O15 | `mesh.delight` | the painted-in light taken out of the colour: the colour drawn from six sides with no light, each view edited by FLUX.2 [klein] 4B on a ComfyUI (one small job a view, only when the card is free), baked back blended by facing; a reframed view is refused | ComfyUI, numpy |
| O16 | `mesh.repaint` | the same, with a reference picture as the second picture: soft sides made sharp, or a colour or outfit variant | ComfyUI, numpy |
| O2 | `generate.model` | a picture to a model on a ComfyUI's own TRELLIS.2 or Pixal3D nodes, at the proven preset, one job, only when the card is free | ComfyUI |
| | `mark.parts` | a part name for every triangle, from regions painted on the mark views | numpy |
| O12 | `mesh.split_part` | a part cut off as its own node (by part or by plane), holes capped, pivot and socket set | numpy |
| O17 | `mesh.articulate` | a part's joint: hinge or slide, axis, range, on the part's node and in `joints.json` | numpy |

`recipe.run prop_finish` runs mend, tidy, measure, uv (when the generated layout is in more than 60 pieces or on more
than one sheet), lod, collision and the gate. `recipe.run prop_hero` runs mend, tidy, measure, retopo, uv, bake,
texture_up (when a ComfyUI is ready, unless skipped), lod, collision and the gate. Both stop at the gate for a look, or at
the first refusal. `options: {"skip": ["mesh.texture_up"]}` leaves a step out.

## What a stage carries

A stage folder holds its `model.glb`, and may hold `lods.json` with `lods\lod<n>.glb` and `collision.json` with
`collision.glb`. A stage that leaves the surface alone (bake, texture up, levels, collision, a joint) carries the levels
and collision of the stage before; a stage that changes the surface drops them and says so.

## Tiers

| | crowd | named | principal | film |
|---|---|---|---|---|
| texel density (pixels a metre) | 128 | 512 | 1024 | 2048 |
| largest sheet | 512 | 1024 | 2048 | 4096 |
| levels kept (share of triangles) | 25% | 50%, 25% | 50%, 25%, 10% | 50%, 25%, 10% |
| level distances (m) | 0, 15 | 0, 10, 25 | 0, 8, 20, 45 | 0, 8, 20, 45 |
| collision tolerance over the hull | 35% | 20% | 12% | 12% |
| retopology quads | — | — | 15,000 | 30,000 |

All starting values, to be tuned at the gate.

## Handing on to RPG_Forge (decision 6)

- `forge.take` takes in a model the forge made, with the `.prov.json` beside it: its real size, and its picture and
  image-to-3D steps mapped to Polysmith's ledger (`rpg_forge`, `trellis2` or `pixal3d` and what they load,
  `flux2_klein_4b`). Nothing on the forge's side is changed.
- `forge.finish` works a hand-off folder in the forge's own form (`handoff.json`, `in\`, `done\`). First call: each model
  in `in\` is taken in and finished by recipe up to the gate. After the looks, a second call exports each passed asset into
  `done\` as `<job id>__polysmith.glb` with its `.prov.json` and import preset, for the forge's `handoff_in`. Polysmith's
  own state for a hand-off is kept in `local\run\handoffs\`.
- `forge.handoff` does the second half for one asset.

The forge's side: `handoff_models_out.bat <name> <game> <try ids>` (or `python -m forge handoff out-models ...`) hands
3D tries out; `handoff_in.bat <name>` files each finished model as a new try beside its parent. `forge_door_test.bat`
runs the whole door both ways.

## Quad retopology

`retopo_install.bat` installs QRemeshify (GPL; QuadWild Bi-MDF inside) into Polysmith's own Blender user folder, after
checking the licence in its manifest. `mesh.retopo` then tries it first, adjusting its scale once toward the asked size;
any remesher that opens edges or adds pieces the source did not have loses.

## What is not built yet

- `mark.parts` by name (masking each view with a segmentation model): no `picture.segment` workflow has been tested, and
  the method's patent look so far is a web search only.
- The `picture.delight` and `texture.repaint` abilities the plan names (Marigold's split into base colour, roughness and
  metal; a whole-model repaint model such as UltraTex): neither has nodes on a ComfyUI here, and installing them would change
  a ComfyUI Polysmith does not own. O15 and O16 run on `picture.edit` (FLUX.2 [klein] 4B) instead.
- The learned joints model (PAct) and learned UV charts (PartUV): not tried (PartUV's code is not commercial-clean as it
  stands).

## Tests

`python tests\test_phase5.py` (quick, numpy only, on a real forge model named in `local\test_things.json`) and
`things_test.bat` (the whole lane through the connector on the real Blender and engine).
