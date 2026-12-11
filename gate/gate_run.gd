extends SceneTree
## Polysmith's gate (section 9.1 of the plan): the game engine judges a model, not Blender.
##
##   <godot> --path gate --rendering-method forward_plus --script res://gate_run.gd -- --input <input.json>
##
## input.json (written by polysmith/gate.py):
##   {"model": "<.glb>", "figure": "<.glb or empty>", "out": "<folder>", "set": {...sets/<name>.json},
##    "light": {...lights/<name>.json}}
##
## The model is read at run time (GLTFDocument), so nothing is imported into this project and the project never
## changes. Every still uses the set's fixed cameras and the named light preset, so two runs can be laid side by side.
## Writes <out>/result.json: the measurements (size, triangles, surfaces, draw calls, texture memory), the stills and
## any errors. Exit 0 when the stills were written.

var inp: Dictionary = {}
var out_dir: String = ""
var vp: SubViewport
var cam: Camera3D
var model: Node3D
var figure: Node3D
var floor_mi: MeshInstance3D
var lights: Array = []
var result: Dictionary = {"stills": [], "errors": [], "notes": []}


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var path: String = ""
	for i in range(args.size()):
		if args[i] == "--input" and i + 1 < args.size():
			path = args[i + 1]
	if path == "":
		printerr("gate: no --input given")
		quit(2)
		return
	var f: FileAccess = FileAccess.open(path, FileAccess.READ)
	if f == null:
		printerr("gate: cannot read %s" % path)
		quit(2)
		return
	var parsed: Variant = JSON.parse_string(f.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		printerr("gate: %s is not a JSON object" % path)
		quit(2)
		return
	inp = parsed
	out_dir = String(inp["out"])
	DirAccess.make_dir_recursive_absolute(out_dir)
	_run.call_deferred()


func _col(a: Variant) -> Color:
	var v: Array = a
	return Color(float(v[0]), float(v[1]), float(v[2]), 1.0 if v.size() < 4 else float(v[3]))


func _dir(az_deg: float, el_deg: float) -> Vector3:
	# azimuth 0 = in front of the model (+Z), positive toward the model's left (+X)
	var a: float = deg_to_rad(az_deg)
	var e: float = deg_to_rad(el_deg)
	return Vector3(sin(a) * cos(e), sin(e), cos(a) * cos(e))


func _all(n: Node, acc: Array) -> Array:
	acc.append(n)
	for c in n.get_children():
		_all(c, acc)
	return acc


func _meshes(n: Node) -> Array:
	var out: Array = []
	for c in _all(n, []):
		if c is MeshInstance3D and (c as MeshInstance3D).mesh != null:
			out.append(c)
	return out


func _aabb(nodes: Array) -> AABB:
	var box: AABB = AABB()
	var first: bool = true
	for n in nodes:
		for mi in _meshes(n):
			var m: MeshInstance3D = mi
			var b: AABB = m.global_transform * m.get_aabb()
			if first:
				box = b
				first = false
			else:
				box = box.merge(b)
	return box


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
	_renderable(n)
	return n as Node3D


func _renderable(n: Node) -> void:
	# a mesh still held as an import mesh is made an ordinary one, so the engine draws and counts it as a game would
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


func _environment(L: Dictionary) -> void:
	var env: Environment = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = _col(L["background"])
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = _col(L["ambient"]["color"])
	env.ambient_light_energy = float(L["ambient"]["energy"])
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.tonemap_exposure = float(L.get("exposure", 1.0))
	var we: WorldEnvironment = WorldEnvironment.new()
	we.environment = env
	vp.add_child(we)
	for d in L["lights"]:
		var spec: Dictionary = d
		var l: DirectionalLight3D = DirectionalLight3D.new()
		l.name = String(spec.get("name", "light"))
		l.light_color = _col(spec["color"])
		l.light_energy = float(spec["energy"])
		l.shadow_enabled = bool(spec.get("shadow", false))
		vp.add_child(l)
		_aim(l, float(spec["azimuth_deg"]), float(spec["elevation_deg"]))
		lights.append({"node": l, "spec": spec})
	var plane: PlaneMesh = PlaneMesh.new()
	plane.size = Vector2(400.0, 400.0)
	var fm: StandardMaterial3D = StandardMaterial3D.new()
	fm.albedo_color = _col(L["floor"]["color"])
	fm.roughness = 0.9
	plane.material = fm
	floor_mi = MeshInstance3D.new()
	floor_mi.mesh = plane
	vp.add_child(floor_mi)


func _aim(l: Node3D, az: float, el: float) -> void:
	var d: Vector3 = _dir(az, el)
	var up: Vector3 = Vector3.UP if absf(d.y) < 0.98 else Vector3.FORWARD
	l.look_at_from_position(d * 20.0, Vector3.ZERO, up)


func _frame(box: AABB, az: float, el: float) -> void:
	var c: Vector3 = box.get_center()
	var r: float = maxf(box.size.length() / 2.0, 0.01)
	var fov: float = float(inp["set"].get("fov_deg", 30.0))
	var dist: float = r / sin(deg_to_rad(fov) / 2.0) * float(inp["set"].get("margin", 1.05))
	var d: Vector3 = _dir(az, el)
	var up: Vector3 = Vector3.UP if absf(d.y) < 0.98 else Vector3.FORWARD
	cam.fov = fov
	cam.near = maxf(dist * 0.01, 0.005)
	cam.far = dist * 20.0 + 50.0
	cam.look_at_from_position(c + d * dist, c, up)


func _frames(n: int) -> void:
	for i in range(n):
		await RenderingServer.frame_post_draw


func _still(name: String, what: String, az: float, el: float) -> Image:
	await _frames(int(inp["set"].get("settle_frames", 4)))
	var img: Image = vp.get_texture().get_image()
	if name != "":
		var p: String = out_dir.path_join(name + ".png")
		img.save_png(p)
		result["stills"].append({"name": name, "file": p, "what": what, "azimuth_deg": az, "elevation_deg": el})
	return img


func _measure() -> Dictionary:
	var tris: int = 0
	var surfaces: int = 0
	var mats: Dictionary = {}
	var tex_bytes: int = 0
	var seen_tex: Dictionary = {}
	for mi in _meshes(model):
		var m: MeshInstance3D = mi
		var mesh: Mesh = m.mesh
		for s in range(mesh.get_surface_count()):
			surfaces += 1
			var arr: Array = mesh.surface_get_arrays(s)
			var idx: Variant = arr[Mesh.ARRAY_INDEX]
			if idx != null and (idx as PackedInt32Array).size() > 0:
				tris += (idx as PackedInt32Array).size() / 3
			else:
				tris += (arr[Mesh.ARRAY_VERTEX] as PackedVector3Array).size() / 3
			var mat: Material = m.get_active_material(s)
			if mat != null:
				mats[mat.get_instance_id()] = true
				if mat is BaseMaterial3D:
					var bm: BaseMaterial3D = mat
					for t in [BaseMaterial3D.TEXTURE_ALBEDO, BaseMaterial3D.TEXTURE_METALLIC, BaseMaterial3D.TEXTURE_ROUGHNESS,
							BaseMaterial3D.TEXTURE_NORMAL, BaseMaterial3D.TEXTURE_EMISSION,
							BaseMaterial3D.TEXTURE_AMBIENT_OCCLUSION, BaseMaterial3D.TEXTURE_ORM]:
						var tx: Texture2D = bm.get_texture(t)
						if tx != null and not seen_tex.has(tx.get_rid()):
							seen_tex[tx.get_rid()] = true
							tex_bytes += int(tx.get_width() * tx.get_height() * 4 * 4 / 3)
	var box: AABB = _aabb([model])
	return {"triangles_lod0": tris, "levels": 1, "surfaces": surfaces, "materials": mats.size(),
			"textures": seen_tex.size(), "texture_bytes_uncompressed": tex_bytes,
			"size_m": {"width": box.size.x, "height": box.size.y, "depth": box.size.z},
			"floor_y_m": box.position.y, "centre_m": [box.get_center().x, box.get_center().y, box.get_center().z]}


func _run() -> void:
	var S: Dictionary = inp["set"]
	var sz: Array = S["size"]
	vp = SubViewport.new()
	vp.size = Vector2i(int(sz[0]), int(sz[1]))
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	vp.positional_shadow_atlas_size = 2048
	root.add_child(vp)
	cam = Camera3D.new()
	vp.add_child(cam)
	cam.current = true
	_environment(inp["light"])
	await _frames(2)
	var tex0: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)
	model = _load(String(inp["model"]))
	if model == null:
		_finish(3)
		return
	vp.add_child(model)
	var fig_path: String = String(inp.get("figure", ""))
	if fig_path != "":
		figure = _load(fig_path)
		if figure != null:
			vp.add_child(figure)
			figure.visible = false
	else:
		result["notes"].append("no scale figure (fetch.bat brings the template it is made from)")
	_hide_collision_nodes(model)
	var levels: Array = []
	for lp in inp.get("lods", []):
		var lv: Node3D = _load(String(lp))
		if lv != null:
			vp.add_child(lv)
			lv.visible = false
			levels.append(lv)
	var col: Node3D = null
	if String(inp.get("collision", "")) != "":
		col = _load(String(inp["collision"]))
		if col != null:
			vp.add_child(col)
			_collision_look(col)
			col.visible = false
	await _frames(3)
	var meas: Dictionary = _measure()
	if levels.size() > 0:
		var per: Array = [meas["triangles_lod0"]]
		for lv in levels:
			per.append(_triangles(lv))
		meas["levels"] = 1 + levels.size()
		meas["triangles_per_level"] = per
	var box: AABB = _aabb([model])
	# draw calls and what the engine drew, for the model alone, from the first turntable camera
	var T: Dictionary = S["turntable"]
	floor_mi.visible = false
	_frame(box, float(T.get("start_deg", 0.0)), float(T["elevation_deg"]))
	await _frames(4)
	var rid: RID = vp.get_viewport_rid()
	meas["draw_calls"] = RenderingServer.viewport_get_render_info(rid, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE,
			RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME)
	meas["primitives_drawn"] = RenderingServer.viewport_get_render_info(rid, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE,
			RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME)
	meas["texture_memory_bytes_engine"] = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED) - tex0
	floor_mi.visible = true
	result["measure"] = meas
	# the turntable
	var n: int = int(T["count"])
	for i in range(n):
		var az: float = float(T.get("start_deg", 0.0)) + 360.0 * i / n
		_frame(box, az, float(T["elevation_deg"]))
		await _still("turn_%03d" % int(round(fmod(az, 360.0))), "turntable", az, float(T["elevation_deg"]))
	# beside a 1.8 m figure
	if figure != null and S.has("scale"):
		var C: Dictionary = S["scale"]
		var fb: AABB = _aabb([figure])
		var gap: float = float(C.get("figure_gap_m", 0.3))
		figure.position.x += (box.end.x + gap) - fb.position.x
		figure.position.z += box.get_center().z - fb.get_center().z
		figure.visible = true
		await _frames(1)
		_frame(_aabb([model, figure]), float(C["azimuth_deg"]), float(C["elevation_deg"]))
		await _still("scale_figure", "beside a 1.8 m figure", float(C["azimuth_deg"]), float(C["elevation_deg"]))
		figure.visible = false
	# one still under a moving light: the key light in four places, side by side
	if S.has("moving_light") and lights.size() > 0:
		var ML: Dictionary = S["moving_light"]
		var key: Dictionary = lights[0]
		var kspec: Dictionary = key["spec"]
		_frame(box, float(ML["azimuth_deg"]), float(ML["elevation_deg"]))
		var panels: Array = []
		for la in ML["light_azimuths_deg"]:
			_aim(key["node"], float(la), float(kspec["elevation_deg"]))
			panels.append(await _still("", "", 0.0, 0.0))
		_aim(key["node"], float(kspec["azimuth_deg"]), float(kspec["elevation_deg"]))
		var w: int = int(sz[0])
		var h: int = int(sz[1])
		var sheet: Image = Image.create_empty(w * 2, h * 2, false, Image.FORMAT_RGBA8)
		for k in range(panels.size()):
			var p: Image = panels[k]
			p.convert(Image.FORMAT_RGBA8)
			sheet.blit_rect(p, Rect2i(0, 0, w, h), Vector2i((k % 2) * w, (k / 2) * h))
		var mp: String = out_dir.path_join("moving_light.png")
		sheet.save_png(mp)
		result["stills"].append({"name": "moving_light", "file": mp, "what": "the key light in four places",
				"light_azimuths_deg": ML["light_azimuths_deg"]})
	# every level of detail, from the same camera, side by side (Thing set: "each level of detail")
	if levels.size() > 0:
		var LV: Dictionary = S.get("levels", {"azimuth_deg": 30, "elevation_deg": 18})
		_frame(box, float(LV["azimuth_deg"]), float(LV["elevation_deg"]))
		var shots: Array = [await _still("", "", 0.0, 0.0)]
		model.visible = false
		for lv in levels:
			lv.visible = true
			shots.append(await _still("", "", 0.0, 0.0))
			lv.visible = false
		model.visible = true
		var lw: int = int(sz[0])
		var lh: int = int(sz[1])
		var row: Image = Image.create_empty(lw * shots.size(), lh, false, Image.FORMAT_RGBA8)
		for k in range(shots.size()):
			var im: Image = shots[k]
			im.convert(Image.FORMAT_RGBA8)
			row.blit_rect(im, Rect2i(0, 0, lw, lh), Vector2i(k * lw, 0))
		var lp2: String = out_dir.path_join("levels.png")
		row.save_png(lp2)
		result["stills"].append({"name": "levels", "file": lp2, "what": "every level of detail, level 0 first",
				"triangles": meas.get("triangles_per_level", [])})
	else:
		result["notes"].append("levels of detail: one (the model as it is); mesh.lod makes explicit levels")
	# the collision drawn over the model
	if col != null:
		var CV: Dictionary = S.get("collision", {"azimuth_deg": 30, "elevation_deg": 25})
		col.visible = true
		_frame(_aabb([model, col]), float(CV["azimuth_deg"]), float(CV["elevation_deg"]))
		await _still("collision", "the collision shapes over the model", float(CV["azimuth_deg"]), float(CV["elevation_deg"]))
		col.visible = false
		meas["collision_shapes"] = _meshes(col).size()
	else:
		result["notes"].append("collision: none yet; mesh.collision makes it")
	_finish(0)


func _triangles(n: Node) -> int:
	var t: int = 0
	for mi in _meshes(n):
		var mesh: Mesh = (mi as MeshInstance3D).mesh
		for s in range(mesh.get_surface_count()):
			var arr: Array = mesh.surface_get_arrays(s)
			var idx: Variant = arr[Mesh.ARRAY_INDEX]
			if idx != null and (idx as PackedInt32Array).size() > 0:
				t += (idx as PackedInt32Array).size() / 3
			else:
				t += (arr[Mesh.ARRAY_VERTEX] as PackedVector3Array).size() / 3
	return t


func _hide_collision_nodes(n: Node) -> void:
	# a delivered model carries its collision as nodes named for the engine's importer; read at run time they would be
	# drawn as surfaces, so they are taken out of what is judged by eye and by count
	for c in _all(n, []):
		if c is Node3D and (String(c.name).ends_with("-colonly") or String(c.name).ends_with("-convcolonly")):
			(c as Node3D).visible = false
			c.get_parent().remove_child(c)


func _collision_look(n: Node) -> void:
	var m: StandardMaterial3D = StandardMaterial3D.new()
	m.albedo_color = Color(1.0, 0.45, 0.1, 0.35)
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.cull_mode = BaseMaterial3D.CULL_DISABLED
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	for mi in _meshes(n):
		(mi as MeshInstance3D).material_override = m


func _finish(code: int) -> void:
	var info: Dictionary = Engine.get_version_info()
	result["godot"] = String(info.get("string", ""))
	result["adapter"] = RenderingServer.get_video_adapter_name()
	result["exit"] = code
	var f: FileAccess = FileAccess.open(out_dir.path_join("result.json"), FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(result, " "))
		f.close()
	print("POLYSMITH_GATE_DONE %d" % code)
	quit(code)
