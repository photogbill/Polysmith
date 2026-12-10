# Changelog

Each entry is the commit message push.bat was given. Newest at the bottom.

## 2026-12-10

Phase 0: ground

Polysmith can now:
- install its own small Python environment (no PyTorch), with every cache and temporary file kept inside its folder
- check itself with doctor: Python packages, Blender, Godot, every ComfyUI it can find, what each can do (ready,
  nearly with the exact fix, or not here), whether the shipped image-to-3D workflow fits that ComfyUI's nodes, which
  stages are off without one, the card lock, the licence ledger and the templates
- talk to any ComfyUI through its published interface: local, another computer, or a hosted service with a key and
  route prefix; route each ability to the first ComfyUI ready for it
- read the model files each generation ability needs from ComfyUI's own image-to-3D template, and list them with
  their folders and sources
- share a graphics card politely: one job per ComfyUI, wait for other people's jobs, an optional lock file shared with
  another program, free memory after heavy jobs, out-of-memory named and never retried, only its own request stopped
  on a timeout
- fetch its template heads (MakeHuman system assets, face units and visemes; ICT-FaceKit light) beside their licences,
  pinned and hash-checked
- keep a licence ledger of every tool, model, template and published method in the plan, read at each source, with
  the licence texts and, for a method written from a paper, a record of its patent search
- describe three optional abilities (picture de-lighting, segmentation by part names, texture repaint) that have no
  shipped workflow yet, without counting them as faults
- log every run in its own folder, and one log a day
- push with a message checked for attribution lines and private words, and a size guard

Licence: GPL-3.0-or-later.


