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
  any face that queues a job starts it, and it stops by itself after three quiet minutes.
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

`polysmith.bat` starts the service and opens its page (this computer only, on the first free port from 8770). Home
shows the queue, the card, ComfyUI and what waits for a look; Assets shows every asset as a card, and one asset with
its 3D view (textured, clay, wire, normals), its stages, Blender looks, marks, gate and licences, with buttons for the
Phase 1 operations; Runs shows every run with its command, result and output. The 3D view is three.js 0.187.0 (MIT),
kept in `polysmith\web\static\vendor\three` so the page works with no network.
