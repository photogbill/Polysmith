# The connector, the operations and the window

Polysmith has three faces on one service: the connector (an assistant, through MCP), the window (a person, in the
browser) and the command line (`python -m polysmith op ...`). All three call `polysmith/ops.py`, so they always see the
same state.

## Setting the connector up

1. `install.bat` once (Polysmith's own environment, `local\venv`).
2. `mcp_setup.bat`: makes the connector's own small environment (`local\venv_mcp`: the MCP library and Pillow), runs the
   self-test, and offers to add Polysmith to the Claude desktop app's settings file. It changes that file only if you
   say Y, and keeps a copy of it first. Then quit the app fully and open it again.
3. If the app still shows no Polysmith tools: `mcp_extension.bat` makes `local\mcp\polysmith.mcpb`, an extension file
   you install from the app's Extensions page (Advanced settings, Install Extension). It then offers to take the
   settings-file entry out, since one way in is enough.

The connector listens on no network port. Every call runs in Polysmith's own environment, one process a call.

## The seven tools

| Tool | What it does |
|---|---|
| `polysmith_status` | the job queue, the card lock, ComfyUI, Blender, the engine, the disk, the newest assets, what waits for a look |
| `polysmith_search` | finds the operation for a wish, with its exact input |
| `polysmith_call` | runs one operation: `op`, `input`, `who`, `dry_run`, `idempotency_key` |
| `polysmith_job` | one job |
| `polysmith_wait` | waits up to 50 s for a job, then shows it |
| `polysmith_look` | a picture of an asset: `view`, `shading`, `pose`, `stage` |
| `polysmith_pictures` | any picture in `work\` by path, downsized |

## The operations (Phase 1)

`status`, `asset.new`, `asset.get`, `asset.list`, `asset.checkpoint`, `asset.rollback`, `asset.note`, `mesh.tidy`,
`mesh.measure`, `look`, `mark.views`, `mark.add`, `mark.lift`, `mark.list`, `mark.clear`, `gate.run`, `gate.result`,
`gate.sets`, `licence.list`, `licence.check`, `comfy.check`, `jobs.list`, `jobs.get`.
`python -m polysmith ops` lists them with their input.

Rules every operation keeps:

- A change is signed with `who`. `dry_run` says what would happen and changes nothing. A retried call with the same
  `idempotency_key` is never done twice.
- Every changing operation checkpoints first; `asset.rollback` puts any stage back. A stage folder never changes once
  written. Nothing is deleted: a rolled-back stage, a cleared mark, a failed stage are moved under `work\<id>\_moved\`.
- Sizes are in metres, Y is up, and the model's front faces +Z, in every answer about a model.
- Long work (`mesh.tidy`, `mark.views`, `gate.run`) answers at once with a job id. One worker runs the jobs in order;
  any face that queues a job starts it, and it stops by itself after three quiet minutes. One worker, truly: a worker
  holds a lock (`local\run\worker.lock`, held by the operating system for its whole life), so a second can never take a
  job while the first is inside one. When Polysmith's code changes, the worker hands over only between jobs, and the
  fresh worker waits for the old one to end (up to 30 s; one started beside a busy worker leaves).
- An operation that would use a tool not marked commercial-OK refuses, unless the asset is `test only`; a test-only
  asset can never be exported.

## The asset folder

```
work\<id>\asset.json          the record: sources, every stage (operation, parameters, tools, input and output hashes,
                              who, when), checkpoints, marks, the gate, the licence line of every tool, notes
work\<id>\in\                 what it was made from, as given
work\<id>\stages\<nn>_<op>\   each stage's model.glb and run.json
work\<id>\checkpoints\        the record as it was before each change
work\<id>\looks\<stage>\      pictures made for a look, with their cameras; made again only when missing
work\<id>\marks\              marks and the triangles they landed on
work\<id>\gate\<run>\         the gate's stills and measurements
work\<id>\_moved\             anything that would have been deleted
```

## The window

The whole window, every section and what each calls, is `docs\WINDOW.md`. In short: `polysmith.bat` starts the service and opens its page (this computer only, on the first free port from 8770). Home
shows the queue, the card, ComfyUI and what waits for a look; Assets shows every asset as a card, and one asset with
its 3D view (textured, clay, wire, normals), its stages, Blender looks, marks, gate and licences, with buttons for the
Phase 1 operations; Runs shows every run with its command, result and output. The 3D view is three.js 0.187.0 (MIT),
kept in `polysmith\web\static\vendor\three` so the page works with no network.

## Phase 5: the object lane's operations

`mesh.mend`, `mesh.retopo`, `mesh.uv`, `mesh.bake`, `mesh.texture_up`, `mesh.lod`, `mesh.collision`, `asset.export`,
`forge.take`, `forge.finish`, `forge.handoff`, `recipe.run`, `generate.model`, `mark.parts`, `mesh.split_part`,
`mesh.articulate`, `mesh.straighten`, `mesh.delight`, `mesh.repaint`. They live in `polysmith\ops_things.py` and `polysmith\things_more.py`; what each does, the tiers and
the hand-off to RPG_Forge are in `docs\THINGS.md`.

- Long ones (retopo, uv, bake, texture_up, lod, collision, forge.finish, recipe.run, generate.model) answer with a job id.
- A ComfyUI job (`mesh.texture_up`, `generate.model`) is sent only when the card lock is free and no one else's work is
  in that ComfyUI's queue; `wait: true` waits for them instead. Out of memory is never retried.
- `asset.export` and `forge.handoff` refuse an asset that has not passed the gate, is test only, or used a tool that is
  not commercial-OK.

## Phase 8: skin's operations

`skin.new`, `skin.source`, `skin.delight`, `skin.pin`, `skin.tone`, `skin.base`, `skin.measure`, `skin.gate`, `recipe.skin`.
They live in `polysmith\ops_skin.py` and `polysmith\skin\`; what each does is in `docs\SKIN.md`.

- `skin.new` makes a skin asset from a finished head asset, which it only reads; the rest run on any head asset.
- `skin.base` is a stage like the head's (its `head.npz` and `model.glb`), with the scatter, thin and occlusion pictures
  beside it; `skin.gate` is the Skin set (also reached as `gate.run` with `set: skin`).
- `skin_steps.bat` runs them on the test subject in `local\head_subject.json`.

## Phase 2: the head's operations

`head.new`, `head.landmarks`, `head.fit`, `head.delight`, `head.bake`, `head.skin_detail`, `head.eyes`, `head.mouth`,
`head.shapes`, `head.lod`, `head.join`, `head.export`, `head.gate`, `recipe.head_only`. They live in `polysmith\ops_head.py` and
`polysmith\head\`; what each does is in `docs\HEAD.md`.

- Every one but `head.new` and `head.export` is long and answers with a job id. Each changing one checkpoints first; every
  stage keeps the head's whole state in `head.npz` beside its `model.glb` (the head alone, its shapes by ARKit name).
- `head.join` writes the head on its body as the stage's model; the head's own `.glb` stays in the last head stage.
- `head.gate` is the Head set; its stills are judged with `gate.result` as any gate run's are. For the shapes that break it
  also draws each part alone and the whole unlit (the run's `parts\` folder) and lists every material as the engine
  loaded it (`materials_loaded` in `judged.json`), so a defect can be traced to its mesh.
- `head.lod` writes the close-up head (`model.glb`) and the gameplay head (`gameplay.glb`, its short list of shapes) in
  one stage; `head.join` and `head.gate` take the close-up head.
- `phase2_test.bat` runs Phase 2 from the connector alone: `head.new` on the subject in `local\head_subject.json`, then
  `recipe.head_only` as one job (`polysmith_wait` until it ends), then the stills the look needs through
  `polysmith_pictures`. The look itself is given with `gate.result`.
