extends SceneTree
## Polysmith's gate drawing through the shared scene (build R, R0.3): the kit's polysmith_look_scene.gd, its light
## presets and its person script, in the gate's own project, so the gate's picture can be held against the kit's.
##
##   <godot> --path gate --rendering-method forward_plus --script res://gate_look.gd -- --input <input.json>
##
## input.json (written by polysmith/ops_look.py):
##   {"out": folder, "kit": the kit's folder, "mode": "card" | "head",
##    "presets": [names or dictionaries] (card: one card still each), "preset": name (head),
##    "glb": a head or person .glb (head), "units_per_metre": the file's units per metre (default 1),
##    "size": [w, h] (default 1920 x 1080)}
## head: the model loaded by the kit's person script, framed from its eyes as the kit frames it, under the preset:
## look_front.png, look_three_quarter.png, and the grey card (card.png). card: card_<preset>.png for each preset.
## Writes <out>/result.json: the stills, every card's boxes, the scene's notes.

var inp: Dictionary = {}
var out_dir: String = ""
var vp: SubViewport
var cam: Camera3D
var look
var result: Dictionary = {"stills": [], "cards": [], "errors": [], "notes": []}


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var path: String = ""
	for i in range(args.size()):
		if args[i] == "--input" and i + 1 < args.size():
			path = args[i + 1]
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if typeof(parsed) != TYPE_DICTIONARY:
		printerr("gate_look: cannot read %s" % path)
		quit(2)
		return
	inp = parsed
	out_dir = String(inp["out"])
	DirAccess.make_dir_recursive_absolute(out_dir)
	_run.call_deferred()


func _shot(name: String) -> void:
	await look.frames(6)
	var p: String = out_dir.path_join(name + ".png")
	vp.get_texture().get_image().save_png(p)
	result["stills"].append({"name": name, "file": p})


func _run() -> void:
	var sz: Array = inp.get("size", [1920, 1080])
	vp = SubViewport.new()
	vp.size = Vector2i(int(sz[0]), int(sz[1]))
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	root.add_child(vp)
	cam = Camera3D.new()
	vp.add_child(cam)
	cam.current = true
	var kit: String = String(inp.get("kit", ""))
	var scr: Script = load(kit.path_join("polysmith_look_scene.gd"))
	if scr == null:
		result["errors"].append("the kit's shared scene could not be loaded from " + kit)
		_finish(3)
		return
	look = scr.new()
	look.setup(vp, cam, kit)
	var upm: float = float(inp.get("units_per_metre", 1.0))
	if String(inp.get("mode", "head")) == "card":
		for p in inp.get("presets", []):
			var L: Dictionary = look.light(p, upm)
			if L.is_empty():
				result["errors"].append("no preset %s" % str(p))
				continue
			var c: Dictionary = await look.card_still(Vector3(0, 0, 0), 0.3 * upm, [], out_dir, "card_" + String(L.get("name", "preset")))
			c["preset"] = String(L.get("name", ""))
			result["cards"].append(c)
		_finish(0)
		return
	look.light(inp.get("preset", "kit"), upm)
	look.hold_hair_still = bool(inp.get("hold_hair_still", false))
	var d: Dictionary = look.load_dressed(String(inp.get("glb", "")), vp)
	if d.is_empty():
		result["errors"].append("the kit could not load " + String(inp.get("glb", "")))
		_finish(4)
		return
	await look.frames(3)
	var f: Dictionary = look.face_frame(d["model"])
	result["face"] = {"target": [f["target"].x, f["target"].y, f["target"].z], "span": f["span"], "eye_span": f["eye_span"]}
	look.look(f["target"], f["span"], 0.0, 0.0)
	await _shot("look_front")
	look.look(f["target"], f["span"], 35.0, 0.0)
	await _shot("look_three_quarter")
	if not bool(look.current.get("no_card", false)):
		result["card"] = await look.card_still(f["target"], f["span"], [d["model"]], out_dir)
	_finish(0)


func _finish(code: int) -> void:
	if look != null:
		result["notes"].append_array(look.notes)
	result["godot"] = Engine.get_version_info()
	result["adapter"] = RenderingServer.get_video_adapter_name()
	var f: FileAccess = FileAccess.open(out_dir.path_join("result.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(result, " "))
	f.close()
	quit(code)
