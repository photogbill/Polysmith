"# Polysmith" 

Polysmith makes 3D characters and objects that a commercial game can ship: heads, hair, hands and bodies; props,
furniture, vehicles and building pieces. It is free software (GPL-3.0-or-later): use it for anything, including paid
work; what you make with it is yours.

It is at its first stage (Ground). What works now:

- **`install.bat`** makes Polysmith's own small Python environment in `local\venv` (no PyTorch: heavy models stay in
  ComfyUI). Every download cache and temporary file stays under `local\`, never on `C:\` or in your user folder.
- **`doctor.bat`** checks everything and says the exact fix for each gap: Python packages, Blender, Godot, every
  ComfyUI it can find (the two default addresses and any you list), what each ComfyUI can do (ready, nearly, not here),
  whether the shipped image-to-3D workflow fits its nodes, which stages are switched off without one, the card lock, the
  licence ledger and the templates. It only reads; it starts nothing and sends no job.
- **`fetch.bat`** fetches the template assets (MakeHuman system assets, face units and visemes; ICT-FaceKit light), each
  beside its licence, and saves the licence pages the ledger cites.
- **`lock_test.bat`** tests the card lock against another program on the same computer that honours the same lock file.
- **`push.bat`** commits and pushes with the message in `COMMIT_MESSAGE.txt`.

Settings for one computer live in `local\settings.json` (never pushed). A ComfyUI is a connection there:

```json
{"connections": [{"name": "main", "url": "http://127.0.0.1:8188"}]}
```

Optional fields: `key` (sent as `X-API-Key` to a hosted service), `api_prefix` (`/api` for Comfy Cloud), `folder` (the
ComfyUI folder, if it is on this computer), `managed_elsewhere` (never started or stopped by Polysmith), `lock_file` (a
card lock shared with another program), `shares_card_with` (other ComfyUIs on the same card). Blender and Godot are found
by themselves; if not, put their paths in `"blender"` and `"godot"`.

Everything Polysmith runs is logged: one log a day in `logs\`, and one folder a run in `logs\runs\` with the command, all
it said and its result.

The plan is `docs\BUILD_PLAN.md`; the research behind every tool and its licence is `docs\RESEARCH_LEDGER.md`, and the
ledger Polysmith itself reads is `polysmith\licences.json`. Quick tests: `python tests\test_phase0.py`.

## Phase 1: core, connector, look, gate

- **`polysmith.bat`** starts Polysmith and opens its window: Home (the queue, the card, ComfyUI, what waits for a look),
  Assets (each with a 3D view in textured, clay, wire or normals, its stages, pictures, marks and gate) and Runs.
- **`mcp_setup.bat`** makes Polysmith a connector an assistant can use from a chat (seven tools: status, search, call,
  job, wait, look, pictures). It adds Polysmith to the Claude desktop app's settings only if you say Y, keeping a copy
  of the file first. If the app shows no Polysmith tools after a full restart, **`mcp_extension.bat`** makes an
  extension file to install from the app instead.
- **`phase1_test.bat`** runs this phase's test from the connector alone on a real model (named in
  `local\test_model.json`): take in, tidy, measure, look, the gate, a mark, roll back.

What an asset goes through, by name (`python -m polysmith ops` lists them all): `asset.new`, `mesh.tidy`,
`mesh.measure`, `look`, `mark.views` / `mark.add` / `mark.lift`, `gate.run` / `gate.result`, `asset.rollback`. Every
change checkpoints first and nothing is deleted. Sizes are metres, Y is up, the front faces +Z. Pages: `docs\CONNECTOR.md`,
`docs\MARKS.md`, `docs\GATE.md`. Quick tests: `python tests\test_phase1.py`.
