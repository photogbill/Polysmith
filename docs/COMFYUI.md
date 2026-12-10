# Polysmith and ComfyUI

Polysmith never loads a generative model itself. Anything generative goes to a ComfyUI, through ComfyUI's own published
interface only: `/system_stats`, `/object_info`, `/models/<folder>`, `/upload/image`, `/prompt`, `/queue`,
`/history/<id>`, `/view`, `/free`, `/interrupt`. Every stage that is not generative works with no ComfyUI at all.

## Connections

A connection is an entry in `local\settings.json` → `connections`:

| Field | Meaning |
|---|---|
| `name`, `url` | what to call it, and where it answers |
| `key` | sent as the `X-API-Key` header (a hosted service such as Comfy Cloud) |
| `api_prefix` | `/api` for Comfy Cloud, whose routes live under it; empty otherwise |
| `folder`, `output_folder` | the ComfyUI folder, only when it is on this computer (results are then copied, not downloaded) |
| `start_command` | how a .bat may start it; empty means Polysmith never starts it |
| `managed_elsewhere` | another program owns it: Polysmith never starts, stops or reconfigures it |
| `lock_file` | a card lock file shared with another program (same protocol as the other program's) |
| `shares_card_with` | addresses of other ComfyUIs on the same graphics card |
| `holds_card_while_up` | this ComfyUI holds the card for as long as it is running (a second ComfyUI kept for one job) |

The two default addresses (`127.0.0.1:8188`, portable and manual installs; `127.0.0.1:8000`, the Desktop app) are always
tried as well.

## Abilities

| Ability | Used by | Needs |
|---|---|---|
| `generate.trellis2` | `generate.model` | ComfyUI 0.34.0+, its own TRELLIS.2 nodes, and the files `comfy models` lists |
| `generate.pixal3d` | `generate.model` | the same nodes, and the files `comfy models` lists |
| `picture.edit` | `hair.flow` (optional) | a picture-editing model in `models/diffusion_models` |
| `texture.upscale` | `mesh.texture_up` (optional) | any model in `models/upscale_models` |
| `rig.person`, `rig.thing` | `body.rig` | the ComfyUI-UniRig node pack |

The two generation abilities read the files they need from the shipped template (each loader node names its file, its
folder and where it is published), pruned to the side of the template's switch the ability uses. Each ability on each
connection is **ready**, **nearly** (with the exact gap and fix) or **not here**, and goes to the first connection that is
ready. `doctor` also builds the shipped request against a running ComfyUI's own node list and says whether it fits,
without sending it.

## The shipped workflow

`workflows\_comfy_templates\3d_pixal3d_trellis2_image_to_model.json` is ComfyUI's own image-to-3D template (MIT, its
licence beside it). `workflows\<ability>\map.json` names the node and field for the picture, the model switch, the
resolution, the triangle budget, the texture size, the seed and the result, and the presets (1024 is proven on a 16 GB
card; 512 is marked untested until someone runs it on a smaller card).

## Sharing the card

One job per connection at a time; the queue is looked at first and someone else's jobs are waited for; the lock file is
taken first when one is set, and beaten while the job runs; ComfyUI is asked to free its memory after a heavy job; an
out-of-memory answer, recognised from ComfyUI's own words, is never simply retried; on a timeout only Polysmith's own
request is interrupted and taken out of the queue.

## Commands

```
python -m polysmith comfy find       every ComfyUI that answers
python -m polysmith comfy check      abilities, routes, stages switched off (JSON)
python -m polysmith comfy models     every model file the generation abilities need, its folder, where it is published
python -m polysmith doctor --pretend-missing a.safetensors,b.safetensors
```
