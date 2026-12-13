# From nothing to a first model: a picture and a ComfyUI

This page takes you from a download to a game-ready prop that has passed the gate. It needs a ComfyUI (any install: the
portable one, the Desktop app, one on another computer). With no ComfyUI at all, read
[a model and no ComfyUI](START_MODEL.md) instead.

Everything below is done on Windows. Mac notes are in [MAC.md](MAC.md).

## What you need

| | Which | Why |
|---|---|---|
| A folder on a work drive | anywhere but the system drive | Polysmith keeps its environment, caches, work and logs inside its own folder |
| Python | 3.10, 3.11 or 3.12 from python.org, with "Add python.exe to PATH" ticked | Polysmith's own small environment (no PyTorch in it) |
| Blender | 4.2 or later | tidying, looks, levels of detail |
| Godot | 4.4 or later, the standard build (not .NET); keep its *console* program | the gate: a model passes only when the game engine shows it well |
| ComfyUI | 0.34.0 or later (0.44.0 is known to work), its own TRELLIS.2 nodes | a picture to a model |
| A graphics card | 16 GB is the only size proven so far | the 512 setting for smaller cards is untested |

## 1. Install Polysmith

1. Download Polysmith (the green Code button, Download ZIP, or `git clone`) and unpack it into a folder on your work
   drive, for example `E:\Tools\Polysmith`.
2. Double-click **`install.bat`**. It makes Polysmith's own Python environment in `local\venv` and checks that no
   PyTorch came in. It ends by running the doctor.
3. Double-click **`fetch.bat`**. It fetches the templates (heads, hands, the 1.8 m figure the gate stands things
   beside) and the licence pages, each file checked against its size and hash.

## 2. Show Polysmith your programs

Run **`doctor.bat`**. It looks for Blender and Godot in the usual places. If it cannot find one, it says so with the fix:
put its path in the window's Settings page (or in `local\settings.json` as `"blender"` and `"godot"`).

## 3. Connect your ComfyUI

1. Start your ComfyUI as you always do. Polysmith never starts, stops or changes a ComfyUI it does not own.
2. Double-click **`polysmith.bat`**. The window opens in your browser (it is served from this computer only).
3. Open **Connect**. Polysmith asks the two default addresses (`127.0.0.1:8188` for a portable or manual install,
   `127.0.0.1:8000` for the Desktop app) and any you add. For a ComfyUI on another computer, start it there with
   `--listen` and type its address under *Add a ComfyUI*.
4. Each ComfyUI gets a card with what it can do: **ready**, **nearly** (with the exact gap and the fix, such as
   "this file is missing; it goes in `models/vae`; get it here") or **not here**. For a picture to a model you need
   `generate.trellis2` ready. *Model files the shipped workflows need* lists every file, the folder it goes in and where
   it is published. Copy each into its folder, then open Connect again. Polysmith downloads nothing into a ComfyUI.
5. Press **Make the test model**. Polysmith draws its own test picture (a wooden stool) and sends one job, only when your
   card and your ComfyUI's queue are free. A few minutes later it is a test-only asset under **Things**.

## 4. Your first model

1. Take a picture of one thing on a plain ground: a chair, a lamp, a crate. It should not show a person.
2. **Things › Make one from a picture.** Give the picture (*Pick…*), a name, `kind` (prop, vehicle, creature, or
   piece for a building piece), `tier` (named is the everyday one) and its real height, for example `{"height": 0.9}`.
   Press **Run**. The job runs on your ComfyUI (about five minutes on a 16 GB card) and becomes a new asset.
3. Open it. Under **Do**, choose **recipe.run** (it is filled in with `prop_finish`) and press **Run**. Polysmith mends it,
   tidies it to its real size, measures it, gives it new texture coordinates if the generated ones are shattered, makes
   its levels of detail and its collision, and sends it through the gate. Each step is its own stage; nothing is ever
   lost (Roll back puts any stage back).
4. The **Gate** page shows the engine's stills: a turntable, the thing beside a 1.8 m figure, every level of detail, the
   collision, and one still under a moving light. If the measurements failed, the run says what failed. If they passed,
   look at the stills and press **Give the look**: *pass*, or *fail* with what is wrong (from a fixed list) and where
   (click the still).
5. Once it has passed: **Do › asset.export**. What a game takes is in `work\<asset>\out\`: one `.glb` with its levels and
   collision, its `.prov.json` (how it was made, under which licences) and an import preset for the engine.

## A person's body

A person is made in parts: the body from one picture, the head from a portrait (its own lane), the hair from its own
lane, and Polysmith joins them. So the picture for the **body** asks for something a picture of a whole person usually
does not show:

- **The hair up, short or none.** Long hair over the neck, the shoulders and the back is made into the body's own mesh.
  Polysmith then has to take it off the shoulders and lay a sloped collar (a yoke) over the cut, and the body's own
  shoulders are lost under it.
- **The neck and the tops of the shoulders clear**: no high collar, no scarf, no hood. The new head's neck is set into the
  body's collar, so the collar has to be seen.
- **Standing straight in an A-pose**, arms 30 to 45 degrees from the sides, nothing held, nothing hanging from the arms
  (a strap, a pouch, a sheath) that a rigger could tie to the wrong limb.
- **Its real height** given at `body.new` (`height_m`).

`body.new` measures the body as it arrives (`take_in` in its answer): its shoulder tops against its height, the length
its neck will have under a true-size head, and how much of its neck and shoulders its own hair covers. A body that
arrives with the hair up or none, its neck and shoulders clear (its hair at most 3% of them), **keeps its own shoulders**:
`body.join_head` takes no hair off and lays no yoke. Shoulders that sit low or a neck that is long are moved into range
by `body.proportions` (at most 4 cm a joint, every motion kept); anything sticking out of the body (a flap or blade made
by the generator) is said at the door and failed at the gate until it is mended. All of it is in [BODY.md](BODY.md).

When the body has already been made from a picture with the hair down, `body.start_picture` makes the picture again
from the character's own: one edit on the card (hair tied up, neck and shoulders clear, arms a little away, nothing
loose), written beside the asset with the words it used. Look at it, then make the body from it. A body made against
the rule still works: the join takes its hair off and lays a collar over the cut (`body.mend` lays it on the body in the
clothing's own material), but the shoulders are then the collar's, not the body's.

## A head's skin: the portrait

The head is coloured from its portrait (Phase 8, [SKIN.md](SKIN.md)). Light painted into the portrait ends up painted
on the head, so the portrait for a head asks for:

- **Flat, soft, frontal light**: a large light near the camera, or open shade; no light from one side.
- **Matte skin**: no shine on the forehead, the nose or the cheekbones (powder, or the light kept soft).
- **No hard shadows**: none under the nose, none of the jaw on the neck.
- **Hair off the face and the neck**, the ears showing if they can.
- **Eyes open, mouth shut**, the face square to the camera and level.

`skin.source` measures a portrait against each of these and says which it misses; nothing is refused. `skin.delight`
then takes out what light it can (the broad light, highlights, hard shadow edges) and says how much is left.

The portrait also gives the head its shape (build R): `head.fit` solves a camera and the template's own identity shapes
against the portrait's face points, and the model made from the picture gives only depth. So the face's outline should
be visible: hair pushed back from the cheeks and jaw, nothing over the chin. Heavy liner and lashes are not carried onto
the head's lids; make-up belongs to the skin's make-up layer.

## The colours

Every card and the 3D view's *how made* shading colour each part by how it was made: generated, template, library,
baked, made by rule, hand-edited, script, brought in. A model whose history holds a tool that is not marked
commercial-OK cannot be exported; the asset's page says which.

## When something goes wrong

Every run has its own folder under `logs\runs\` with its command, everything it said and its result; the window's
**Runs** page shows them. Out of memory on the graphics card is never simply retried: the answer says what to step down to.
