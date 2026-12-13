# The window (section 10 of the plan)

`polysmith.bat` starts Polysmith's service and opens its window: a page in your browser, served from this computer only
(127.0.0.1, the first free port from 8770). The window has no logic of its own. Every page shows what an operation
returns, and every button calls an operation, the same ones an assistant calls through the connector. A person and an
assistant always see the same state.

## The sections

Each area has its own section in the sidebar, and nothing is mixed.

| Section | What is there | Operations it calls |
|---|---|---|
| Home | the jobs, ComfyUI, Blender, the engine, the card, the disk; what waits for a look; the newest work | `status`, `asset.cards` |
| Connect | this computer (Blender, the engine, Python packages, templates, the gate project, card locks, what is switched off); every ComfyUI found or added with each ability ready, nearly or not here and the exact fix for each gap; where each ability goes; the model files and where they are published; add or take out a ComfyUI; one small test model; your own workflows | `programs.check`, `comfy.check`, `comfy.models`, `comfy.connect`, `comfy.test`, `comfy.workflow_*` |
| Assets | every asset as a card: its picture, tier, stage, gate result and how it was made; filters; take a model in | `asset.cards`, `asset.new` |
| People | one person: Head, Hair, Hands, Body and Motions as tabs, each with its stages, its 3D view and its stills | `asset.get`, `asset.stage`, `asset.made`, the `head.*`, `hands.*`, `body.*` operations |
| Things | one thing: its stages, levels of detail and collision; make one from a picture | `generate.model`, the `mesh.*` operations, `recipe.run` |
| Hair lab | the mark views with the marks drawn on them (draw or move a mark by hand), then each step from the split to the gate, each with its pictures | `hair.mark`, `mark.get`, `mark.clear`, the `hair.*` operations |
| Gate | walls of stills by set, pass and fail, before and after; the look given on each run | `gate.runs`, `gate.result` |
| Runs | every run: what ran, who, how long, how it ended, its whole output | (the run folders) |
| Licences | every tool, its licence as read, where and when, the verdict, the patent look, and the assets it touched | `licence.uses` |
| Notes | notes between a person and an assistant about an asset: a plain list by asset | `notes.list`, `asset.note` |
| Settings | the folders, the Blender and engine paths, the ComfyUI options, the card lock, the window's name and port, the light presets, the tiers' starting budgets | `settings.get`, `settings.set` |
| Operations | every operation with its exact input, as an assistant sees it, each with its own form | any |
| Guide | this page, the README and the other pages, as written | |

## The 3D view

three.js (MIT, kept in the repository so the page needs no network). Orbit with the mouse; *frame* puts the model back in
view. Shadings: textured, clay, wire, normals, and **how made**. When the model has them: a slider for every shape (the
face's 52 ARKit shapes and visemes), the bone list (click a bone to see its weights), the model's own motions (click one
to play it), a level-of-detail switch and the collision shapes drawn over the model.

## How made

Every part is coloured by how it was made, in the 3D view and on the cards, read by `asset.made` from the asset's own
history: **generated** (a generative model made it), **template** (a clean pre-made template), **library** (a hairstyle,
a motion set), **baked** (its surface baked or repainted), **made by rule** (built by Polysmith's own code from
measured rules), **hand-edited** (shaped by marks a person drew), **script** (changed by a recorded script) and
**brought in** (a model from elsewhere, as it came). The parts list on each asset's page says it in words: the shape's
origin and the surface's.

## Drawing marks by hand (the Hair lab)

1. Choose where to mark: **on the target** (before the split: what the colours cannot tell, such as hair that looks
   like skin, or a collar that looks like hair) or **on the split hair** (the parting, anything tied or braided).
2. **Draw the mark views**: the seven views appear in a strip; click one to draw on it.
3. Pick a mark: *parting* is a line (click along it, double-click or Enter to end); *tie*, *braid*, *hair* and
   *not hair* are regions (click round them, click the first corner to close). Each new region gets the next free name
   (`hair`, `hair_2` ...).
4. **Move a mark**: drag any corner. Hold Shift and drag inside a region (or along a line) to move the whole mark.
   Backspace takes back the last corner while drawing; Escape drops the drawing.
5. **Save the marks.** Each mark is sent with `hair.mark` and lifted onto the model at once. A moved mark is taken off
   first (`mark.clear`: kept aside, never deleted) and given again with its new points. ✕ beside a mark takes it off.

## Giving a look

On a gate run, **Give the look**: pass, or fail with each defect from the fixed list and where it is (click the place
on a still). *Is this one better than an earlier run?* asks the question twice with the order swapped; it counts only
when both answers agree. A look never overrules a failed measurement.

## Files from your computer

*Pick…* beside any file field sends the file to the service, which keeps it in `local\uploads\` and fills in its path;
nothing leaves this computer. Typing a full path works the same.
