# From nothing to a first model: your own workflow

You have a ComfyUI set up the way you like it: a favourite node pack, a quantised model for a smaller card, a generator
Polysmith has never heard of. Any generative step can use your own workflow instead of the one Polysmith ships. Do the
first two parts of [a picture and a ComfyUI](START_PICTURE.md) (install, fetch, doctor, Connect), then this page.

## How it works

Polysmith finds the nodes it must fill in and read by their **titles**. You build the workflow in ComfyUI, give those
nodes the titles below, export it in ComfyUI's API format, and bring it in. Polysmith checks it, keeps a copy in
`local\workflows\<ability>\`, and enters it in its licence record as **unread** until you say what is in it.

| Title | The node | Which abilities |
|---|---|---|
| `POLYSMITH_IMAGE` | the Load Image node the picture goes into | every ability but rigging |
| `POLYSMITH_IMAGE_2` | a second picture (a reference), optional | picture.edit |
| `POLYSMITH_MESH` | the node that loads the model to rig | rig.person, rig.thing |
| `POLYSMITH_TEXT` | the words of an edit | picture.edit |
| `POLYSMITH_SEED` | the seed, optional | any |
| `POLYSMITH_RESOLUTION` | the generation resolution, optional | generate.* |
| `POLYSMITH_FACES` | the triangle budget, optional | generate.* |
| `POLYSMITH_TEXTURE` | the texture size, optional | generate.* |
| `POLYSMITH_OUT_MODEL` | the node that saves the `.glb` (its file name prefix is set) | generate.*, rig.* |
| `POLYSMITH_OUT_IMAGE` | the node that saves the picture (its file name prefix is set) | picture.edit, texture.upscale |

Polysmith puts each value into the field it expects on that node (`image`, `seed`, `filename_prefix` and so on). If
your node calls the field something else, add its name after a colon in the title, for example
`POLYSMITH_SEED:noise_seed`; if Polysmith cannot tell, it says so and lists the node's fields.

## A worked example: your own picture-to-model workflow

This starts from ComfyUI's own image-to-3D template, which is what Polysmith ships, so you can see each step work before
you swap in anything of your own.

1. **Open the template.** In ComfyUI, open the template browser, find the 3D section, and open the image-to-model
   template for TRELLIS.2 and Pixal3D. Load a picture into its Load Image node and run it once in ComfyUI, so you know
   it works on your card.
2. **Change what you want.** For example lower the Decimate Mesh node's target for lighter models, or replace the
   model loader with a quantised model from a node pack you trust. Run it again in ComfyUI.
3. **Title the nodes.** Right-click a node, *Title*, and type the title exactly:
   - the **Load Image** node: `POLYSMITH_IMAGE`
   - the node that **saves the 3D model** (Save 3D): `POLYSMITH_OUT_MODEL`
   - one **KSampler**: `POLYSMITH_SEED` (any other samplers keep their own seeds)
   - the **Decimate Mesh** node: `POLYSMITH_FACES` (optional; if Polysmith says it has none of the fields it knows, use
     `POLYSMITH_FACES:<its field>` as the title)
4. **Export it in API format.** In ComfyUI's menu: *Workflow › Export (API)*. (If that item is missing, turn on the
   developer options in ComfyUI's settings.) Save it as, say, `my_trellis.json`. The ordinary *Save* format is
   refused, with this same advice, because it does not say what each node is given.
5. **Bring it in.** In Polysmith's window: **Connect › Your own workflows**. Pick the file, choose
   `generate.trellis2`, name it `my_trellis`, press **Bring it in**. Polysmith reads the titles, names the fields it will
   fill, and lists every model file the workflow names. A node pack known to carry libraries that are for research
   only (the two NVIDIA rasteriser libraries some community 3D packs install) is named at once, and the workflow is
   marked not commercial-OK.
6. **Check it against your ComfyUI.** Press **Check against a running ComfyUI**. Polysmith compares the workflow with
   your ComfyUI's own node list and model lists (nothing is sent) and says which nodes or files are missing and which
   node pack each node comes from.
7. **Say what is in it.** Under *Say what is in it*, give one line for each model file and each node pack: what it is,
   its licence as you read it at its source, where you read it, and whether it allows commercial use. Or name an entry
   Polysmith's ledger already has (for example `{"what": "ComfyUI", "ledger_key": "comfyui"}`). When every one is known and
   commercial-OK, the workflow's state becomes **ok**. Until then it is used only for a test-only asset (give
   `test_only: true`): a model made with it can be looked at and judged, but never exported for a game.
8. **Make a model with it.** **Things › Make one from a picture**, as on the first page. The brought workflow is used for
   `generate.trellis2` while it is marked *in use*; bring in another, or the shipped one is used again when none is.

The same is done from an assistant through the connector: `comfy.workflow_add`, `comfy.workflow_check`,
`comfy.workflow_say` and `comfy.workflow_list`.

## A smaller example to try the titles on

`workflows\_examples\upscale_your_own_api.json` is a four-node upscale workflow already in API format: Load Image
(`POLYSMITH_IMAGE`), an upscale model loader, the upscale, and Save Image (`POLYSMITH_OUT_IMAGE`). Put the name of an
upscale model you have into its loader and bring it in for `texture.upscale` to see the checks without a 3D model.

## What uses a brought workflow today

- **generate.trellis2** and **generate.pixal3d**: `generate.model` sends the workflow in use.
- **picture.edit**, **texture.upscale**, **rig.person**, **rig.thing**: a brought workflow is checked and recorded; their
  stages still send the graph Polysmith builds for them.
