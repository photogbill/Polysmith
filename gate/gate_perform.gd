extends SceneTree
## Polysmith's gate, the Performance set (block D7 of build F): a performance played by the engine.
##
##   stills:  <godot> --path gate --script res://gate_perform.gd -- --input <input.json>
##   film:    <godot> --path gate --write-movie <out>/film.avi --fixed-fps <fps> --resolution 1280x720
##            --script res://gate_perform.gd -- --input <input.json> --film
##
## input.json (written by polysmith/perform/gate_perform.py):
##   {"model": "<a .glb with the performance as an animation>", "animation": "<its name>", "sound": "<line.wav>",
##    "out": "<folder>", "set": {...perform_sets/perform.json}, "light": {...a light preset},
##    "points": {"face": xyz, "face_height_m": f}, "marks": [{"name", "t", "word"}], "duration": seconds,
##    "kit": "<the engine kit's folder, or empty>"}
##
## Stills: the animation seeked to each mark and held there, the face framed by the set's camera, one still each.
## Film: the window shows the set's camera; the animation and the sound start together on the first frame and the
## engine's own movie writer records both until the line ends, then the run quits. With the kit (its folder named),
## the kit's own player plays the track file instead of the .glb's animation, so the gate draws what a game would.
## Writes <out>/result.json (stills, notes, errors) for the stills run; the film run writes film_result.json.
## Build R, R0.3: with the kit, the set draws through its shared scene (polysmith_look_scene.gd): the light preset, the
## head dressed by the kit's person script as a game would, and the grey card (card.png) after the marks.

var inp: Dictionary = {}
var out_dir: String = ""
var film: bool = false
var vp: SubViewport
var cam: Camera3D
var result: Dictionary = {"stills": [], "errors": [], "notes": []}


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var path: String = ""
	for i in range(args.size()):
		if args[i] == "--input" and i + 1 < args.size():
			path = args[i + 1]
		if args[i] == "--film":
			film = true
	var f: FileAccess = FileAccess.open(path, FileAccess.READ)
	if f == null:
		printerr("gate_perform: cannot read %s" % path)
		quit(2)
		return
	var parsed: Variant = JSON.parse_string(f.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		printerr("gate_perform: %s is not a JSON object" % path)
		quit(2)
		return
	inp = parsed
	out_dir = String(inp["out"])
	DirAccess.make_dir_recursive_absolute(out_dir)
	_run.call_deferred()


func _col(a: Variant) -> Color:
	var v: Array = a
	return Color(float(v[0]), float(v[1]), float(v[2]), 1.0 if v.size() < 4 else float(v[3]))


func _v3(a: Variant) -> Vector3:
	var v: Array = a
	return Vector3(float(v[0]), float(v[1]), float(v[2]))


func _dir(az_deg: float, el_deg: float) -> Vector3:
	var a: float = deg_to_rad(az_deg)
	var e: float = deg_to_rad(el_deg)
	return Vector3(sin(a) * cos(e), sin(e), cos(a) * cos(e))


func _all(n: Node, acc: Array) -> Array:
	acc.append(n)
	for c in n.get_children():
		_all(c, acc)
	return acc


func _load(path: String) -> Node3D:
	var doc: GLTFDocument = GLTFDocument.new()
	var st: GLTFState = GLTFState.new()
	var err: int = doc.append_from_file(path, st)
	if err != OK:
		result["errors"].append("could not read %s (error %d)" % [path, err])
		return null
	var n: Node = doc.generate_scene(st)
	if n == null or not (n is Node3D):
		result["errors"].append("%s made no 3D scene" % path)
		return null
	for c in _all(n, []):
		if c is ImporterMeshInstance3D:
			var im: ImporterMeshInstance3D = c
			if im.mesh == null:
				continue
			var mi: MeshInstance3D = MeshInstance3D.new()
			mi.name = im.name
			mi.mesh = im.mesh.get_mesh()
			mi.transform = im.transform
			mi.skin = im.skin
			var parent: Node = im.get_parent()
			parent.add_child(mi)
			parent.move_child(mi, im.get_index())
			mi.skeleton = im.skeleton_path
			parent.remove_child(im)
			im.queue_free()
	return n as Node3D


var look                              # the kit's shared scene (R0.3), when the kit is given


func _environment(L: Dictionary, parent: Node) -> void:
	var kit: String = String(inp.get("kit", ""))
	if kit != "" and FileAccess.file_exists(kit.path_join("polysmith_look_scene.gd")):
		look = load(kit.path_join("polysmith_look_scene.gd")).new()
		look.setup(vp, cam, kit)
		look.light(L, float(inp.get("units_per_metre", 1.0)))
		return
	_environment_own(L, parent)


func _environment_own(L: Dictionary, parent: Node) -> void:
	# the set's own light, kept for a run with no kit (retired for the gate's own runs: R0.3)
	var env: Environment = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = _col(L["background"])
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = _col(L["ambient"]["color"])
	env.ambient_light_energy = float(L["ambient"]["energy"])
	match String(L.get("tonemap", "filmic")):
		"agx":
			env.tonemap_mode = Environment.TONE_MAPPER_AGX
		"aces":
			env.tonemap_mode = Environment.TONE_MAPPER_ACES
		_:
			env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.tonemap_exposure = float(L.get("exposure", 1.0))
	var we: WorldEnvironment = WorldEnvironment.new()
	we.environment = env
	parent.add_child(we)
	for d in L["lights"]:
		var spec: Dictionary = d
		var l: DirectionalLight3D = DirectionalLight3D.new()
		l.light_color = _col(spec["color"])
		l.light_energy = float(spec["energy"])
		l.shadow_enabled = bool(spec.get("shadow", false))
		l.directional_shadow_max_distance = float(inp["set"].get("shadow_max_distance_m", 4.0))
		parent.add_child(l)
		var dv: Vector3 = _dir(float(spec["azimuth_deg"]), float(spec["elevation_deg"]))
		l.look_at_from_position(dv * 20.0, Vector3.ZERO, Vector3.UP if absf(dv.y) < 0.98 else Vector3.FORWARD)


func _frames(n: int) -> void:
	for i in range(n):
		await RenderingServer.frame_post_draw


func _player(n: Node) -> AnimationPlayer:
	for c in _all(n, []):
		if c is AnimationPlayer:
			return c
	return null


func _run() -> void:
	var S: Dictionary = inp["set"]
	var sz: Array = S["size"] if not film else S.get("film_size", [1280, 720])
	vp = SubViewport.new()
	vp.size = Vector2i(int(sz[0]), int(sz[1]))
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	vp.audio_listener_enable_3d = false
	root.add_child(vp)
	if film:
		# the movie writer records the window: the window shows the set's camera
		var tr: TextureRect = TextureRect.new()
		tr.texture = vp.get_texture()
		tr.stretch_mode = TextureRect.STRETCH_SCALE
		tr.set_anchors_preset(Control.PRESET_FULL_RECT)
		root.add_child(tr)
	cam = Camera3D.new()
	vp.add_child(cam)
	cam.current = true
	_environment(inp["light"], vp)
	var model: Node3D = _load(String(inp["model"]))
	if model == null:
		_finish(3)
		return
	vp.add_child(model)
	if look != null:
		look.dress(model, String(inp["model"]), vp)      # R0.3: shaded by the kit's person script
	var P: Dictionary = inp["points"]
	var face: Vector3 = _v3(P["face"])
	var span: float = float(P["face_height_m"]) * float(S.get("span", 1.6))
	var fov: float = float(S.get("fov_deg", 25.0))
	var dist: float = (span / 2.0) / tan(deg_to_rad(fov) / 2.0)
	cam.fov = fov
	cam.near = maxf(dist * 0.02, 0.005)
	cam.far = dist * 20.0 + 10.0
	cam.look_at_from_position(face + _dir(float(S.get("azimuth_deg", 0.0)), float(S.get("elevation_deg", 0.0))) * dist,
		face, Vector3.UP)
	var anim_name: String = String(inp.get("animation", ""))
	var ap: AnimationPlayer = _player(model)
	var kit_player: Node = null
	var kit: String = String(inp.get("kit", ""))
	if kit != "" and FileAccess.file_exists(kit.path_join("polysmith_player.gd")):
		var scr: Script = load(kit.path_join("polysmith_player.gd"))
		if scr != null:
			kit_player = Node.new()
			kit_player.set_script(scr)
			model.add_child(kit_player)
			kit_player.call("setup", model, String(inp.get("track", "")), String(inp.get("sound", "")))
			result["notes"].append("played by the kit's own player")
	if kit_player == null:
		if ap == null or not ap.has_animation(anim_name):
			# generate_scene names a library's animations as they are in the file
			var found: String = ""
			if ap != null:
				for a in ap.get_animation_list():
					if String(a).ends_with(anim_name):
						found = a
			if found == "":
				result["errors"].append("the model has no animation %s" % anim_name)
				_finish(4)
				return
			anim_name = found
	await _frames(4)
	if not film:
		for m in inp["marks"]:
			var mk: Dictionary = m
			var t: float = float(mk["t"])
			if kit_player != null:
				kit_player.call("seek", t)
			else:
				ap.play(anim_name)
				ap.seek(t, true)
				ap.pause()
			await _frames(int(S.get("settle_frames", 4)))
			var img: Image = vp.get_texture().get_image()
			var p: String = out_dir.path_join("mark_%s.png" % String(mk["name"]))
			img.save_png(p)
			result["stills"].append({"name": "mark_" + String(mk["name"]), "file": p, "t": t, "word": mk.get("word", "")})
		if look != null and not bool(look.current.get("no_card", false)):
			result["card"] = await look.card_still(face, span, [model], out_dir)
		_finish(0)
		return
	# the film: animation and sound together, the movie writer stepping time at its fixed rate
	var sp: AudioStreamPlayer = null
	var snd: String = String(inp.get("sound", ""))
	if kit_player != null:
		kit_player.call("play")
	else:
		if snd != "" and FileAccess.file_exists(snd):
			var stream: AudioStreamWAV = AudioStreamWAV.load_from_file(snd)
			if stream != null:
				sp = AudioStreamPlayer.new()
				sp.stream = stream
				root.add_child(sp)
		ap.play(anim_name)
		if sp != null:
			sp.play()
	# with --fixed-fps every drawn frame is exactly 1/film_fps of a second, so the line's length in frames is known
	var frames: int = int(ceil(float(inp.get("duration", 5.0)) * float(inp.get("film_fps", 30))))
	await _frames(maxi(frames, 1))
	var fr: FileAccess = FileAccess.open(out_dir.path_join("film_result.json"), FileAccess.WRITE)
	fr.store_string(JSON.stringify({"film": out_dir.path_join("film.avi"), "frames": frames, "errors": result["errors"]}))
	fr.close()
	quit(0)


func _finish(code: int) -> void:
	result["godot"] = Engine.get_version_info()
	var f: FileAccess = FileAccess.open(out_dir.path_join("result.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(result, "  "))
	f.close()
	quit(code)
