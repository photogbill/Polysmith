# Third-party notices

Polysmith itself is GPL-3.0-or-later (`LICENSE`). It ships one third-party library in this repository, fetches a few
templates and tools when you run its .bat files, and runs other programs that you install yourself. Each is listed here
with its licence as it was read at its source; the full record of every tool, model and method (where and when each
licence was read, its conditions and the assets it touched) is the licence ledger, `polysmith\licences.json`, shown on
the window's Licences page. Copies of the licence texts are in `docs\licences\`.

What you make with Polysmith is yours. A model's `.prov.json` lists every tool its history used and each one's licence
line, and a model whose history holds anything not marked commercial-OK cannot be exported.

## In this repository

| What | Where | Licence | Notice |
|---|---|---|---|
| three.js 0.187.0 | `polysmith\web\static\vendor\three\` | MIT | its licence file is beside it (`LICENSE`) |
| ComfyUI's image-to-3D workflow template (Comfy-Org workflow_templates) | `workflows\_comfy_templates\` | MIT | its licence is beside it |

## Fetched by Polysmith's .bat files (kept in git-ignored folders, each beside its licence)

| What | Fetched by | Licence | Conditions |
|---|---|---|---|
| ICT-FaceKit light (USC ICT) | `fetch.bat` | MIT | the MIT notice travels with copies |
| MakeHuman system assets, face units, visemes; base mesh hm08 and default rig (MPFB2) | `fetch.bat` | CC0 1.0 | none (the face units' contributor is credited on their page as a courtesy) |
| MediaPipe face landmarker model (Google) | `head_steps.bat`, the first time | Apache-2.0 | the Apache-2.0 text travels with copies |
| Dem Bones headers (Electronic Arts SEED) | `build_dembones.bat` | BSD-3-Clause | the BSD notice travels with copies of the built library |
| Eigen 3.4.0 headers | `build_dembones.bat` | MPL-2.0 | per file: Eigen's own files keep their licence and their source stays available |
| QRemeshify (with QuadWild Bi-MDF) | `retopo_install.bat`, into Polysmith's own Blender | GPL-3.0 | installed as a Blender add-on, not shipped in a model |

## Installed into Polysmith's own Python environment by `install.bat`

numpy (BSD-3-Clause), scipy (BSD-3-Clause), Pillow (MIT-CMU), trimesh (MIT), pygltflib (MIT), xatlas (MIT), CoACD (MIT),
mediapipe (Apache-2.0); for the connector, the MCP Python library (MIT). No PyTorch.

## Installed by `rig_install.bat` into a separate rigging ComfyUI (only if you run it)

| What | Licence |
|---|---|
| ComfyUI | GPL-3.0 |
| ComfyUI-UniRig node pack (pinned commit) | GPL-3.0 |
| UniRig (VAST), which the pack fetches | MIT |
| Make-It-Animatable, which the pack fetches | code MIT; its weights' page states Apache-2.0 |
| PyTorch | BSD-3-Clause |
| comfy-env (the pack's environment builder) | MIT |
| pixi (the environment tool comfy-env uses) | BSD-3-Clause |

## Programs you install yourself, which Polysmith runs

| What | Licence |
|---|---|
| Blender | GPL-3.0-or-later (what you make with it is yours) |
| Godot Engine | MIT |
| ComfyUI, and the models you give it | ComfyUI GPL-3.0; each model as its own page states (Connect and the ledger say which the shipped workflow needs) |

## Methods written here from published work

Several of Polysmith's stages are written here from published papers, never from code under a licence that does not
allow it. Each has its own ledger entry (keys beginning `polysmith_`) naming the work it follows and, where it came from
a company's lab, the patent look that was recorded before it was built. A patent look is a record of a search, not legal
advice.
