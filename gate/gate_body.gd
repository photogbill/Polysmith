extends SceneTree
## Polysmith's gate, the Body and Hands sets (section 9.1 of the plan): the game engine draws the person in the poses that
## break models. Polysmith measured the same poses first, on the processor, from this very file (polysmith/body/checks.py).
##
##   <godot> --path gate --rendering-method forward_plus --script res://gate_body.gd -- --input <input.json>
##
## input.json (written by polysmith/body/gate_body.py):
##   {"model": "<person .glb>", "out": "<folder>", "set": {...body_sets/<set>.json}, "light": {...a light preset},
##    "stills": [{"name", "what", "pose": {bone: [x, y, z, w]} (absolute local rotations) | "clip": name, "time": s,
##                "on": [x, y, z], "span": metres, "azimuth_deg", "elevation_deg", "light_azimuth_deg" (optional)}]}
##
## A pose is set bone by bone on the skeleton (each bone's local rotation, the rest's own place); a still of a motion is
## the engine's own AnimationPlayer at that time, so the motion library is played by the engine itself. Every still uses
## the set's field of view, size and settle time. Writes <out>/result.json: stills, the skeleton's bones, the motions the
## engine found, triangles, and any errors. Nothing is imported into the project. Build R: each still also says where
## the engine put the bones named in input.json's "report_bones" (world, metres), so the gate measures the pose drawn.
## Build P: each still is drawn a second time without light into own_colour/<name>.png (off with "own_colour_stills":
## false), so black is judged only where the surface's own colour is not black.

var inp: Dictionary = {}
var out_dir: String = ""
var vp: SubViewport
var cam: Camera3D
var lights: Array = []
var result: Dictionary = {"stills": [], "errors": [], "notes": []}
var env_node: WorldEnvironment


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var path: String = ""
	for i in range(args.size()):
		if args[i] == "--input" and i + 1 < args.size():
			path = args[i + 1]
	var f: FileAccess = FileAccess.open(path, FileAccess.READ)
	if f == null:
		printerr("gate_body: cannot read %s" % path)
		quit(2)
		return
	var parsed: Variant = JSON.parse_string(f.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		printerr("gate_body: %s is not a JSON object" % path)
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
	# the coarser levels (Body_LOD1 ...) ride in the same file; the gate looks at the full mesh only
	var lod := RegEx.new()
	lod.compile("_LOD[1-9][0-9]*$")
	for c in _all(n, []):
		if c is MeshInstance3D and lod.search(String(c.name)) != null:
			(c as MeshInstance3D).visible = false
	return n as Node3D


func _environment(L: Dictionary) -> void:
	for l in lights:
		(l["node"] as Node).queue_free()
	lights.clear()
	if env_node != null:
		env_node.queue_free()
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
	env_node = WorldEnvironment.new()
	env_node.environment = env
	vp.add_child(env_node)
	for d in L["lights"]:
		var spec: Dictionary = d
		var l: DirectionalLight3D = DirectionalLight3D.new()
		l.light_color = _col(spec["color"])
		l.light_energy = float(spec["energy"])
		l.shadow_enabled = bool(spec.get("shadow", false))
		l.directional_shadow_max_distance = float(inp["set"].get("shadow_max_distance_m", 8.0))
		vp.add_child(l)
		_aim(l, float(spec["azimuth_deg"]), float(spec["elevation_deg"]))
		lights.append({"node": l, "spec": spec})


func _aim(l: Node3D, az: float, el: float) -> void:
	var d: Vector3 = _dir(az, el)
	var up: Vector3 = Vector3.UP if absf(d.y) < 0.98 else Vector3.FORWARD
	l.look_at_from_position(d * 20.0, Vector3.ZERO, up)


func _look(target: Vector3, span_m: float, az: float, el: float) -> void:
	var fov: float = float(inp["set"].get("fov_deg", 25.0))
	var dist: float = (span_m / 2.0) / tan(deg_to_rad(fov) / 2.0)
	cam.fov = fov
	cam.near = maxf(dist * 0.02, 0.005)
	cam.far = dist * 20.0 + 10.0
	var d: Vector3 = _dir(az, el)
	var up: Vector3 = Vector3.UP if absf(d.y) < 0.98 else Vector3.FORWARD
	cam.look_at_from_position(target + d * dist, target, up)


func _frames(n: int) -> void:
	for i in range(n):
		await RenderingServer.frame_post_draw


func _bone_index(sk: Skeleton3D, name: String) -> int:
	var k: int = sk.find_bone(name)
	if k < 0:
		k = sk.find_bone(name.replace(":", "_"))
	if k < 0 and name.contains(":"):
		k = sk.find_bone(name.split(":")[-1])
	return k


func _rest_pose(sk: Skeleton3D) -> void:
	for k in range(sk.get_bone_count()):
		var r: Transform3D = sk.get_bone_rest(k)
		sk.set_bone_pose_position(k, r.origin)
		sk.set_bone_pose_rotation(k, r.basis.get_rotation_quaternion())
		sk.set_bone_pose_scale(k, r.basis.get_scale())


func _run() -> void:
	var S: Dictionary = inp["set"]
	var sz: Array = S["size"]
	vp = SubViewport.new()
	vp.size = Vector2i(int(sz[0]), int(sz[1]))
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	root.add_child(vp)
	cam = Camera3D.new()
	vp.add_child(cam)
	cam.current = true
	_environment(inp["light"])
	await _frames(2)
	var model: Node3D = _load(String(inp["model"]))
	if model == null:
		_finish(3)
		return
	vp.add_child(model)
	await _frames(3)
	var sk: Skeleton3D = null
	var ap: AnimationPlayer = null
	for c in _all(model, []):
		if c is Skeleton3D and sk == null:
			sk = c
		if c is AnimationPlayer and ap == null:
			ap = c
	if sk == null:
		result["errors"].append("no skeleton in the model")
		_finish(4)
		return
	var bones: Array = []
	for k in range(sk.get_bone_count()):
		bones.append(String(sk.get_bone_name(k)))
	result["bones"] = bones
	var anims: Array = []
	if ap != null:
		for a in ap.get_animation_list():
			anims.append(String(a))
	result["motions"] = anims
	var tris: int = 0
	for c in _all(model, []):
		if c is MeshInstance3D and (c as MeshInstance3D).mesh != null and (c as MeshInstance3D).visible:
			var mesh: Mesh = (c as MeshInstance3D).mesh
			for s in range(mesh.get_surface_count()):
				var arr: Array = mesh.surface_get_arrays(s)
				var idx: Variant = arr[Mesh.ARRAY_INDEX]
				if idx != null:
					tris += (idx as PackedInt32Array).size() / 3
	result["triangles"] = tris
	var missing: Dictionary = {}
	for st in inp["stills"]:
		var spec: Dictionary = st
		if ap != null:
			ap.stop()
		_rest_pose(sk)
		if spec.has("clip"):
			if ap == null or not ap.has_animation(String(spec["clip"])):
				result["errors"].append("the engine has no motion %s" % String(spec["clip"]))
				continue
			ap.play(String(spec["clip"]))
			ap.seek(float(spec.get("time", 0.0)), true)
			ap.pause()
		if spec.has("pose"):
			var pose: Dictionary = spec["pose"]
			for bn in pose.keys():
				var k: int = _bone_index(sk, String(bn))
				if k < 0:
					missing[String(bn)] = true
					continue
				var q: Array = pose[bn]
				sk.set_bone_pose_rotation(k, Quaternion(float(q[0]), float(q[1]), float(q[2]), float(q[3])))
		if spec.has("pose_t"):                       # helper bones: their place set by their rule (body.correctives)
			var pt: Dictionary = spec["pose_t"]
			for bn in pt.keys():
				var k2: int = _bone_index(sk, String(bn))
				if k2 >= 0:
					sk.set_bone_pose_position(k2, _v3(pt[bn]))
		if spec.has("light_azimuth_deg"):
			for l in lights:
				var ls: Dictionary = l["spec"]
				if String(ls.get("name", "")) == "key":
					_aim(l["node"], float(spec["light_azimuth_deg"]), float(ls["elevation_deg"]))
		_look(_v3(spec["on"]), float(spec["span"]), float(spec.get("azimuth_deg", 0.0)), float(spec.get("elevation_deg", 0.0)))
		await _frames(int(S.get("settle_frames", 4)))
		var img: Image = vp.get_texture().get_image()
		var p: String = out_dir.path_join(String(spec["name"]) + ".png")
		img.save_png(p)
		# build R, R0.8: where the engine itself put the bones the measures read (the hips' drop, the feet on the floor)
		var at: Dictionary = {}
		for bn in inp.get("report_bones", []):
			var kb: int = _bone_index(sk, String(bn))
			if kb >= 0:
				var gp: Vector3 = (sk.global_transform * sk.get_bone_global_pose(kb)).origin
				at[String(bn)] = [gp.x, gp.y, gp.z]
		# build P: the same view without light (every surface in its own colour), beside it in own_colour\, so R0.2
		# judges black only where the surface itself is not black (a figure in black clothes read as a black still)
		var pa: String = ""
		if bool(inp.get("own_colour_stills", true)):
			DirAccess.make_dir_recursive_absolute(out_dir.path_join("own_colour"))
			_unlit(model, true)
			await _frames(2)
			pa = out_dir.path_join("own_colour").path_join(String(spec["name"]) + ".png")
			vp.get_texture().get_image().save_png(pa)
			_unlit(model, false)
		result["stills"].append({"name": String(spec["name"]), "file": p, "what": String(spec.get("what", "")),
				"bones_at": at, "own_colour": pa})
		if spec.has("light_azimuth_deg"):
			_environment(inp["light"])
	if missing.size() > 0:
		result["notes"].append("bones the engine did not find by name: %s" % ", ".join(PackedStringArray(missing.keys())))
	result["godot"] = Engine.get_version_info()
	_finish(0)


func _unlit(node: Node, on: bool) -> void:
	## every surface drawn in its own colour (no light), or given back its own material
	for c in _all(node, []):
		if not (c is MeshInstance3D) or (c as MeshInstance3D).mesh == null:
			continue
		var m: MeshInstance3D = c
		for s in range(m.mesh.get_surface_count()):
			if not on:
				m.set_surface_override_material(s, null)
				continue
			var mat: Material = m.get_active_material(s)
			if mat is BaseMaterial3D:
				var u: BaseMaterial3D = (mat as BaseMaterial3D).duplicate()
				u.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				m.set_surface_override_material(s, u)


func _finish(code: int) -> void:
	var f: FileAccess = FileAccess.open(out_dir.path_join("result.json"), FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(result, " "))
		f.close()
	quit(code)
