# Marks and looks

## Looks

`polysmith_look` (operation `look`) asks Blender's Workbench for a picture of any stage of an asset.

- **Views:** front, back, left, right, top, bottom, three_quarter (`side` is left; `left` is the model's own left, +X),
  or a camera given as `{kind, eye, target, up, ortho_size | fov_deg, size}` in glTF space. The face, hand and hairline
  views need a person's landmarks and come with Phases 2 to 4.
- **Shadings:** textured, clay, wire (wire over clay), normals (x red, y green, z blue in glTF space), weights (a bone's
  skin weights; needs a skeleton), uv (the colour texture with the UV layout drawn on it, made without Blender), flow
  (the hair lab's flow field: Phase 3).
- **Pose:** rest. Named poses and shapes come with the skeleton and the face shapes.

Pictures are RGBA with a clear background, kept under `work\<id>\looks\<stage>\` with their camera, and made again only
when missing. Marks lifted onto the same model are drawn over every look.

## One camera, read the same way everywhere

`polysmith\geom\cameras.py` defines every camera once. Blender renders with it (`cameras.to_blender`) and Polysmith's own
numpy renderer (RPG_Forge's rasterizer) uses it to say which triangle each pixel of the picture shows. `mark.views`
checks the two against each other: the outline of Blender's picture and the outline of Polysmith's triangle map,
compared as intersection over union; near 1.0 means a mark drawn on the picture lands where Polysmith thinks it does.

## Marks

1. `mark.views`: six sides and a three-quarter view of a stage, 768 pixels, each saved with its camera.
2. `mark.add`: on one view, a `point`, `line`, `region` (a polygon) or `box`, in that picture's pixels ([x, y] from the
   top-left corner), with a name and a purpose (hair, cut, hinge, seam, part, loop, collar, loose_clothing, defect,
   test, note). The same name on several views is one mark.
3. `mark.lift`: every pixel the mark covers names the triangle it shows. Points and lines take the union of what each
   view marked. A region or box given on several views is voted per triangle among the views that saw it; triangles no
   view saw take their neighbours' answer; disagreement is counted and reported. Each answer says how many triangles,
   where their centre is in metres, and a check that does not lean on the triangle map: each triangle's centre,
   projected back through the same camera, lies on the mark within the triangle's own size.
4. `mark.list`, `mark.clear` (moved under `_moved\`, never deleted).

A mark belongs to the model it was given on. After a later stage changes the model, `mark.list` says the mark was lifted
on an earlier model; give it again on the new views.

The lifting is written here from published ideas (SAMesh, arXiv 2408.13679, and the same face-index map and per-face
vote in other papers); no code was taken. Its ledger entry is `polysmith_mark_lift`, with its patent look.
