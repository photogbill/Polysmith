extends SceneTree
## The kit alone (block E3 of build F):
##   <godot> --path <kit>/test_project --script res://kit_test.gd -- --glb <a person or head .glb> --out <folder>
##          [--track <perform.json> --sound <line.wav>]
## Loads the .glb through the kit's person script (no gate code), frames the face from its eyes, and writes the
## front, three-quarter and close stills, each state turned full on its own, the bare face, and (with a track) three
## moments of the performance; then result.json with what the kit set up. Exit 0 when the stills were written.
## Build R, R0.3: the scene, the light (--preset, default "kit") and the framing are the kit's shared scene
## (polysmith_look_scene.gd and polysmith_look_presets.json), the very ones every gate set draws through; the grey
## card is drawn last (card.png, its boxes in result.json) so Polysmith can say whether the light reads middle grey.

var out_dir: String = ""
var args: Dictionary = {}
var vp: SubViewport
var cam: Camera3D
var result: Dictionary = {"stills": [], "notes": [], "errors": []}


func _initialize() -> void:
	var a: PackedStringArray = OS.get_cmdline_user_args()
	for i in range(a.size() - 1):
		if a[i].begins_with("--"):
			args[a[i].substr(2)] = a[i + 1]
	out_dir = String(args.get("out", "user://kit_test"))
	DirAccess.make_dir_recursive_absolute(out_dir)
	_run.call_deferred()


func _frames(n: int) -> void:
	for i in range(n):
		await RenderingServer.frame_post_draw


func _shot(name: String) -> void:
	await _frames(4)
	var p: String = out_dir.path_join(name + ".png")
	vp.get_texture().get_image().save_png(p)
	result["stills"].append({"name": name, "file": p})


var look      # the kit's shared scene (polysmith_look_scene.gd)


func _look(target: Vector3, span: float, az: float) -> void:
	look.look(target, span, az, 0.0, 25.0)


func _run() -> void:
	vp = SubViewport.new()
	vp.size = Vector2i(1920, 1080)
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	root.add_child(vp)
	cam = Camera3D.new()
	vp.add_child(cam)
	cam.current = true
	# finish_test.py copies this project and the kit (as res://kit) into local\run, so the kit is loaded the way a
	# game loads it: from inside the project. Run from here, it falls back to the kit folder above.
	var kit: String = "res://kit"
	if not FileAccess.file_exists(kit.path_join("polysmith_person.gd")):
		kit = ProjectSettings.globalize_path("res://").path_join("..").simplify_path()
	result["kit"] = kit
	var scene_script: Script = load(kit.path_join("polysmith_look_scene.gd"))
	if scene_script == null:
		result["errors"].append("the kit's shared scene could not be loaded from " + kit)
		_finish(3)
		return
	look = scene_script.new()
	look.setup(vp, cam, kit)
	look.light(String(args.get("preset", "kit")), float(args.get("units_per_metre", "1.0")))
	var person_script: Script = load(kit.path_join("polysmith_person.gd"))
	if person_script == null:
		result["errors"].append("the kit's person script could not be loaded from " + kit)
		_finish(3)
		return
	var person: Node3D = Node3D.new()
	person.set_script(person_script)
	if String(args.get("still_hair", "0")) == "1":       # look.parity: the hair at rest in both projects
		person.set("sway_alive", false)
	vp.add_child(person)
	var model: Node3D = person.call("load_person", String(args.get("glb", "")))
	if model == null:
		result["errors"].append("the model could not be loaded: " + String(args.get("glb", "")))
		_finish(4)
		return
	await _frames(3)
	(result["notes"] as Array).append_array(person.get("notes") as Array)
	look.soften(person)          # hair strips: the Hair set's light blur on the scene's shadowed lights
	# the face from its eyes (the shared scene's framing)
	var fr: Dictionary = look.face_frame(model)
	var face: Vector3 = fr["target"]
	var span: float = fr["span"]
	# the whole figure first when it is one (the Person set's full length and waist up, build F, G2)
	var box: AABB = look.box_of(model)        # the shared scene's box (a skinned figure's bones, when its meshes disagree)
	result["figure_height_m"] = box.size.y
	if box.size.y > 1.0:
		_look(box.get_center(), box.size.y * 1.08, 0.0)
		await _shot("kit_full_length")
		_look(box.get_center() + Vector3(0, box.size.y * 0.25, 0), box.size.y * 0.55, 20.0)
		await _shot("kit_waist_up")
	_look(face, span, 0.0)
	await _shot("kit_front")
	_look(face, span, 35.0)
	await _shot("kit_three_quarter")
	_look(face, span * 0.45, 20.0)
	await _shot("kit_cheek_close")
	_look(face, span, 90.0)
	await _shot("kit_profile")
	_look(face, span, 0.0)
	person.call("set_makeup", 0.0)
	await _shot("kit_bare_face")
	person.call("set_makeup", 1.0)
	for s in ["flush", "pallor", "sweat", "tears", "grime", "bruise", "sun"]:
		person.call("set_state", s, 1.0)
		await _shot("kit_state_" + s)
		person.call("set_state", s, 0.0)
	if args.has("track"):
		var pl: Node = person.call("play_performance", String(args["track"]), String(args.get("sound", "")))
		for at in [0.8, 2.0, 5.0]:
			pl.call("seek", at)
			await _shot("kit_perform_%s" % str(at).replace(".", "_"))
	if not bool(look.current.get("no_card", false)):
		result["card"] = await look.card_still(face, span, [model], out_dir)
	_finish(0)


func _finish(code: int) -> void:
	if look != null:
		(result["notes"] as Array).append_array(look.notes)
	var f: FileAccess = FileAccess.open(out_dir.path_join("result.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(result, "  "))
	f.close()
	quit(code)
