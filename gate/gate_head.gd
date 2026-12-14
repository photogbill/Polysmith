extends SceneTree
## Polysmith's gate, the Head set (section 9.1 of the plan): the game engine judges a head, not Blender.
##
##   <godot> --path gate --rendering-method forward_plus --script res://gate_head.gd -- --input <input.json>
##
## input.json (written by polysmith/head/gate_head.py):
##   {"head": "<head .glb>", "body": "<the head on its body .glb, or empty>", "out": "<folder>",
##    "set": {...head_sets/head.json}, "light": {...a light preset}, "body_light": {...the game's light preset},
##    "points": {"eyes": xyz, "mouth": xyz, "face": xyz, "eye_span_m": f, "face_height_m": f},
##    "body_points": {"face": xyz, "face_height_m": f},
##    "kit": the engine kit's folder, "head_scale_to_file": how many of the head file's units make a metre}
##
## Build P, P0.4: the set draws through the kit's shared scene (polysmith_look_scene.gd, build R's R0.3), as the Skin,
## Person and Performance sets do: its light presets at the head's own scale, the head dressed by the kit's person
## script (the kit's skin, iris, cornea and hair shaders: what a game draws), the views on the face framed from the
## eyes as the kit frames them (so look.parity can hold this set's front still against the kit's), the grey card
## drawn once (card.png), and one more still, front_flat: the whole head without light, for the measures that must
## not move with the light (a face's outline and proportions). The set's own scene, as it was, is kept beside this
## file in _moved\ and is still what draws when no kit is given.
##
## Every still uses the set's fixed cameras (framed on the head's own points) and the named light preset, so two runs
## can be laid side by side. Shapes are set by name on every mesh that has them (the head, the teeth, the tongue).
## Writes <out>/result.json: the measurements (triangles, surfaces, shapes by name per mesh, texture memory, size), the
## stills and any errors. Exit 0 when the stills were written. Nothing is imported into the project.

var inp: Dictionary = {}
var out_dir: String = ""
var vp: SubViewport
var cam: Camera3D
var lights: Array = []
var result: Dictionary = {"stills": [], "errors": [], "notes": []}
var env_node: WorldEnvironment
var look                              # the kit's shared scene (R0.3); null: the set's own scene
var file_scale_div: float = 1.0       # the joined figure is in metres already: the head's scale is divided back
var kit_person: Node                  # the kit's person script over the head (null when not dressed)


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var path: String = ""
	for i in range(args.size()):
		if args[i] == "--input" and i + 1 < args.size():
			path = args[i + 1]
	var f: FileAccess = FileAccess.open(path, FileAccess.READ)
	if f == null:
		printerr("gate_head: cannot read %s" % path)
		quit(2)
		return
	var parsed: Variant = JSON.parse_string(f.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		printerr("gate_head: %s is not a JSON object" % path)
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


func _meshes(n: Node) -> Array:
	var out: Array = []
	for c in _all(n, []):
		if c is MeshInstance3D and (c as MeshInstance3D).mesh != null:
			out.append(c)
	return out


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


func _environment(L: Dictionary) -> void:
	# R0.3: the light through the kit's shared scene, at the drawn model's scale (the head's file units per metre;
	# 1 for the joined figure, which is in metres). Without a kit, the set's own scene as before.
	if look == null:
		var kit: String = String(inp.get("kit", ""))
		var scr: Script = load(kit.path_join("polysmith_look_scene.gd")) if kit != "" else null
		if scr == null:
			if kit != "":
				result["notes"].append("the kit's shared scene was not found at %s: the set's own scene draws" % kit)
			_environment_own(L)
			return
		look = scr.new()
		look.setup(vp, cam, kit)
	var upm: float = float(inp.get("head_scale_to_file", 1.0)) / file_scale_div
	var Lc: Dictionary = L.duplicate(true)
	if (inp["set"] as Dictionary).has("shadow_max_distance_m"):
		Lc["shadow_max_distance_m"] = float(inp["set"]["shadow_max_distance_m"])
	look.light(Lc, upm)
	lights.clear()
	var specs: Array = Lc.get("lights", [])
	for i in range(look.lights.size()):
		var l: DirectionalLight3D = look.lights[i]
		# build R, R1: one cascade over the head's few metres (the nose's shadow drew stair-stepped with four)
		l.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
		lights.append({"node": l, "spec": specs[i] if i < specs.size() else {}})
	env_node = look.env_node


func _environment_own(L: Dictionary) -> void:
	for l in lights:
		if is_instance_valid(l["node"]):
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
	# a game's own preset may name its tonemapper and film (agx, aces or filmic; contrast, white)
	match String(L.get("tonemap", "filmic")):
		"agx":
			env.tonemap_mode = Environment.TONE_MAPPER_AGX
			env.tonemap_agx_contrast = float(L.get("contrast", 1.25))
			env.tonemap_agx_white = float(L.get("white", 16.29))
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
		# a head is judged a metre or two from the camera: the engine's default shadow reaches 100 m, so its texels are
		# centimetres wide and nothing as small as a mouth or an eye socket is ever in shadow (the inside of an open
		# mouth was lit like the face). The set says how far shadows reach, as a game's close-up camera would
		l.directional_shadow_max_distance = float(inp["set"].get("shadow_max_distance_m", 4.0))
		l.shadow_blur = float(spec.get("shadow_blur", 0.5))
		# build R, R1: one cascade over the head's few metres, not four: the nose's shadow on the cheek was drawn with
		# stair-stepped edges (a 50 mm hard step the picture measures took for a patch)
		l.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
		vp.add_child(l)
		_aim(l, float(spec["azimuth_deg"]), float(spec["elevation_deg"]))
		lights.append({"node": l, "spec": spec})


func _aim(l: Node3D, az: float, el: float) -> void:
	if look != null:
		look.aim(l, az, el)
		return
	var d: Vector3 = _dir(az, el)
	var up: Vector3 = Vector3.UP if absf(d.y) < 0.98 else Vector3.FORWARD
	l.look_at_from_position(d * 20.0, Vector3.ZERO, up)


func _look(target: Vector3, span_m: float, az: float, el: float) -> void:
	# a camera that holds span_m metres across the picture's height, at the set's field of view
	var fov: float = float(inp["set"].get("fov_deg", 25.0))
	var dist: float = (span_m / 2.0) / tan(deg_to_rad(fov) / 2.0)
	if look != null:
		look.look(target, span_m, az, el, fov)
		return
	cam.fov = fov
	cam.near = maxf(dist * 0.02, 0.005)
	cam.far = dist * 20.0 + 10.0
	cam.look_at_from_position(target + _dir(az, el) * dist, target, Vector3.UP)


func _frames(n: int) -> void:
	for i in range(n):
		await RenderingServer.frame_post_draw


func _still(name: String, what: String) -> Image:
	await _frames(int(inp["set"].get("settle_frames", 4)))
	var img: Image = vp.get_texture().get_image()
	if name != "":
		var p: String = out_dir.path_join(name + ".png")
		img.save_png(p)
		result["stills"].append({"name": name, "file": p, "what": what})
	return img


func _shape(node: Node, name: String, value: float) -> int:
	# set a shape by name on every mesh that has it; returns how many meshes had it
	var n: int = 0
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		var k: int = m.find_blend_shape_by_name(name)
		if k >= 0:
			m.set_blend_shape_value(k, value)
			n += 1
	return n


func _shapes_clear(node: Node) -> void:
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		if m.mesh is ArrayMesh:
			for k in range((m.mesh as ArrayMesh).get_blend_shape_count()):
				m.set_blend_shape_value(k, 0.0)


func _measure(node: Node) -> Dictionary:
	var tris: int = 0
	var surfaces: int = 0
	var shapes: Dictionary = {}
	var seen_tex: Dictionary = {}
	var tex_bytes: int = 0
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		var mesh: Mesh = m.mesh
		for s in range(mesh.get_surface_count()):
			surfaces += 1
			var arr: Array = mesh.surface_get_arrays(s)
			var idx: Variant = arr[Mesh.ARRAY_INDEX]
			if idx != null and (idx as PackedInt32Array).size() > 0:
				tris += (idx as PackedInt32Array).size() / 3
			var mat: Material = m.get_active_material(s)
			if mat is BaseMaterial3D:
				var bm: BaseMaterial3D = mat
				for t in [BaseMaterial3D.TEXTURE_ALBEDO, BaseMaterial3D.TEXTURE_NORMAL, BaseMaterial3D.TEXTURE_ROUGHNESS,
						BaseMaterial3D.TEXTURE_METALLIC, BaseMaterial3D.TEXTURE_ORM]:
					var tx: Texture2D = bm.get_texture(t)
					if tx != null and not seen_tex.has(tx.get_rid()):
						seen_tex[tx.get_rid()] = true
						tex_bytes += int(tx.get_width() * tx.get_height() * 4 * 4 / 3)
		var names: Array = []
		if mesh is ArrayMesh:
			var am: ArrayMesh = mesh
			for k in range(am.get_blend_shape_count()):
				names.append(String(am.get_blend_shape_name(k)))
		shapes[String(m.name)] = names
	return {"triangles": tris, "surfaces": surfaces, "shapes_by_mesh": shapes, "textures": seen_tex.size(),
			"texture_bytes_uncompressed": tex_bytes}


func _run() -> void:
	var S: Dictionary = inp["set"]
	var sz: Array = S["size"]
	vp = SubViewport.new()
	vp.size = Vector2i(int(sz[0]), int(sz[1]))
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	vp.positional_shadow_atlas_size = 4096
	# build R, R1: the directional shadow's map sharper and its edge filtered softly (the engine's defaults drew the
	# nose's shadow on the cheek with stair-stepped edges)
	RenderingServer.directional_shadow_atlas_set_size(8192, true)
	RenderingServer.directional_soft_shadow_filter_set_quality(RenderingServer.SHADOW_QUALITY_SOFT_HIGH)
	root.add_child(vp)
	cam = Camera3D.new()
	vp.add_child(cam)
	cam.current = true
	_environment(inp["light"])
	await _frames(2)
	var head: Node3D = _load(String(inp["head"]))
	if head == null:
		_finish(3)
		return
	vp.add_child(head)
	var P: Dictionary = inp["points"]
	var face: Vector3 = _v3(P["face"])
	var fh: float = float(P["face_height_m"])
	var kit_frame: Dictionary = {}
	if look != null:
		# the head dressed by the kit's person script: what a game draws is what the set judges
		kit_person = look.dress(head, String(inp["head"]), vp)
		_keep_kit_materials(head)
		kit_frame = look.face_frame(head)
		result["kit"] = String(inp.get("kit", ""))
		result["face_frame"] = {"target": [kit_frame["target"].x, kit_frame["target"].y, kit_frame["target"].z],
				"span": kit_frame["span"], "eye_span": kit_frame.get("eye_span", 0.0)}
	await _frames(3)
	result["measure"] = _measure(head)
	if look != null and not bool(look.current.get("no_card", false)):
		result["card"] = await look.card_still(face, 1.45 * fh, [head], out_dir)
	# the views (those on the face framed as the kit frames a face, from its eyes, when the kit draws)
	for v in S["views"]:
		var spec: Dictionary = v
		var tgt: Vector3 = _v3(P[String(spec.get("on", "face"))])
		var span: float = float(spec.get("span", 1.3)) * (fh if String(spec.get("by", "face")) == "face" else float(P["eye_span_m"]))
		if not kit_frame.is_empty() and String(spec.get("on", "face")) == "face" and String(spec.get("by", "face")) == "face":
			tgt = kit_frame["target"]
			span = float(kit_frame["span"]) * float(spec.get("span", 1.45)) / 1.45
		_look(tgt, span, float(spec["azimuth_deg"]), float(spec.get("elevation_deg", 0.0)))
		await _still(String(spec["name"]), String(spec.get("what", "")))
		if String(spec["name"]) == "front":
			# the same view without light: a face's outline and proportions are measured here (build P, P0.5)
			_unlit(head, true)
			# build P, P1: drawn from where the portrait's own camera stood (the fit solved it, in eye distances). A
			# ratio between the nose's base, the lips and the eyes' corners changes with the camera's distance (they
			# lie at different depths): from the set's own nearer camera the same face read 3% longer from nose to lip
			var d_io: float = float(inp.get("portrait_camera_eye_distances", 0.0))
			var e_span: float = float(kit_frame.get("eye_span", 0.0)) if not kit_frame.is_empty() else float(P.get("eye_span_m", 0.0))
			var what_flat: String = "front, no light: for the measures that must not move with the light"
			if d_io >= 3.0 and d_io <= 60.0 and e_span > 0.0:
				var d_flat: float = d_io * e_span
				var fov_flat: float = rad_to_deg(2.0 * atan((span / 2.0) / d_flat))
				if look != null:
					look.look(tgt, span, float(spec["azimuth_deg"]), float(spec.get("elevation_deg", 0.0)), fov_flat)
				else:
					cam.fov = fov_flat
					cam.near = maxf(d_flat * 0.02, 0.005)
					cam.far = d_flat * 20.0 + 10.0
					cam.look_at_from_position(tgt + _dir(float(spec["azimuth_deg"]), float(spec.get("elevation_deg", 0.0))) * d_flat, tgt, Vector3.UP)
				result["front_flat_camera"] = {"eye_distances": d_io, "fov_deg": fov_flat, "from": "the portrait's own camera, as the fit solved it"}
				what_flat += " (from the portrait's own camera distance, %.1f eye distances)" % d_io
			await _still("front_flat", what_flat)
			_unlit(head, false)
	# the shapes, front, close
	for v in S["shapes"]:
		var spec: Dictionary = v
		_shapes_clear(head)
		var had: int = 0
		var mix: Dictionary = spec["mix"]
		for k in mix.keys():
			had += _shape(head, String(k), float(mix[k]))
		if had == 0:
			result["notes"].append("no mesh has the shapes of %s" % String(spec["name"]))
		var tgt2: Vector3 = _v3(P[String(spec.get("on", "face"))])
		_look(tgt2, float(spec.get("span", 1.2)) * fh, float(spec.get("azimuth_deg", 0.0)), float(spec.get("elevation_deg", 0.0)))
		await _still(String(spec["name"]), "shape: " + JSON.stringify(mix))
	_shapes_clear(head)
	# the eyes left and right: each eye node turned about its own middle, with the look shapes for the lids
	for side in [["eyes_left", 1.0], ["eyes_right", -1.0]]:
		var turn: float = float(side[1]) * deg_to_rad(float(S.get("eye_turn_deg", 22.0)))
		for nm in ["Eye_L", "Eye_R"]:
			var e: Node = head.find_child(nm, true, false)
			if e != null and e is Node3D:
				(e as Node3D).rotation = Vector3(0, turn, 0)
		_shapes_clear(head)
		if float(side[1]) > 0:
			_shape(head, "eyeLookOut_L", 0.8)
			_shape(head, "eyeLookIn_R", 0.8)
		else:
			_shape(head, "eyeLookOut_R", 0.8)
			_shape(head, "eyeLookIn_L", 0.8)
		_look(_v3(P["eyes"]), 2.2 * float(P["eye_span_m"]), 0.0, 0.0)
		await _still(String(side[0]), "eyes turned %s" % String(side[0]))
	for nm in ["Eye_L", "Eye_R"]:
		var e2: Node = head.find_child(nm, true, false)
		if e2 != null and e2 is Node3D:
			(e2 as Node3D).rotation = Vector3.ZERO
	_shapes_clear(head)
	# every material as the engine loaded it, and what each part draws alone and the whole without light (the set's
	# "parts": a defect is found by where it is, so each mesh and each material is drawn by itself, at half size)
	result["materials"] = _materials(head)
	if S.has("parts"):
		DirAccess.make_dir_recursive_absolute(out_dir.path_join("parts"))
		var hidden: StandardMaterial3D = StandardMaterial3D.new()
		hidden.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		hidden.albedo_color = Color(0, 0, 0, 0)
		result["parts_stills"] = []
		for v in S["parts"]:
			var spec: Dictionary = v
			_shapes_clear(head)
			var pmix: Dictionary = spec.get("mix", {})
			for k in pmix.keys():
				_shape(head, String(k), float(pmix[k]))
			_look(_v3(P[String(spec.get("on", "face"))]), float(spec.get("span", 1.0)) * fh, 0.0, 0.0)
			for what in spec.get("alone", []):
				_alone(head, String(what), hidden)
				await _part_still(String(spec["name"]) + "__" + String(what).replace(":", "_"))
			_alone(head, "", hidden)
			_unlit(head, true)
			await _part_still(String(spec["name"]) + "__unlit")
			_unlit(head, false)
		_shapes_clear(head)
	# one still under a moving light
	if S.has("moving_light") and lights.size() > 0:
		var ML: Dictionary = S["moving_light"]
		var key: Dictionary = lights[0]
		var kspec: Dictionary = key["spec"]
		_look(face, 1.3 * fh, float(ML.get("azimuth_deg", 20.0)), 0.0)
		var panels: Array = []
		for la in ML["light_azimuths_deg"]:
			_aim(key["node"], float(la), float(kspec["elevation_deg"]))
			panels.append(await _still("", ""))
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
		result["stills"].append({"name": "moving_light", "file": mp, "what": "the key light in four places"})
	head.visible = false
	# the head on its body, close, under the game's own light
	var bp: String = String(inp.get("body", ""))
	if bp != "":
		var body: Node3D = _load(bp)
		if body != null:
			file_scale_div = float(inp.get("head_scale_to_file", 1.0))      # the joined figure is in metres
			if inp.has("body_light") and typeof(inp["body_light"]) == TYPE_DICTIONARY:
				_environment(inp["body_light"])
			vp.add_child(body)
			if look != null:
				look.dress(body, bp, vp)
				_keep_kit_materials(body)
			await _frames(3)
			result["measure_body"] = _measure(body)
			var BP: Dictionary = inp["body_points"]
			var bf: Vector3 = _v3(BP["face"])
			var bfh: float = float(BP["face_height_m"])
			for v in S.get("body_views", []):
				var spec: Dictionary = v
				if bool(spec.get("ortho", false)):
					# the ruler (build 2b): straight from the front, orthographic, framed by Polysmith so it can draw its
					# lines on the picture exactly (centre height and height in metres from body_points.ruler)
					if not BP.has("ruler"):
						continue
					var R: Dictionary = BP["ruler"]
					var rc: Vector3 = Vector3(bf.x, float((R["centre"] as Array)[1]), bf.z)
					cam.projection = Camera3D.PROJECTION_ORTHOGONAL
					cam.keep_aspect = Camera3D.KEEP_HEIGHT
					cam.size = float(R["size_m"])
					cam.near = 0.05
					cam.far = 50.0
					cam.look_at_from_position(rc + Vector3(0, 0, 10.0), rc, Vector3.UP)
					await _still(String(spec["name"]), String(spec.get("what", "")))
					cam.projection = Camera3D.PROJECTION_PERSPECTIVE
					continue
				_look(bf + Vector3(0, float(spec.get("lift", 0.0)) * bfh, 0), float(spec.get("span", 2.2)) * bfh,
						float(spec["azimuth_deg"]), float(spec.get("elevation_deg", 0.0)))
				await _still(String(spec["name"]), String(spec.get("what", "")))
			# the join drawn part by part (the set's "body_parts"): the head's meshes alone, the body alone (its cut
			# edge and the yoke over it), and the whole unlit, from the front and the side, in parts\ at half size
			if S.has("body_parts"):
				DirAccess.make_dir_recursive_absolute(out_dir.path_join("parts"))
				if not result.has("parts_stills"):
					result["parts_stills"] = []
				for v in S["body_parts"]:
					var spec: Dictionary = v
					_look(bf + Vector3(0, float(spec.get("lift", 0.0)) * bfh, 0), float(spec.get("span", 3.6)) * bfh,
							float(spec["azimuth_deg"]), float(spec.get("elevation_deg", 0.0)))
					for what in ["head", "body"]:
						_head_or_body(body, what)
						await _part_still("on_body_" + String(spec["name"]) + "__" + what)
					_head_or_body(body, "")
					_unlit(body, true)
					await _part_still("on_body_" + String(spec["name"]) + "__unlit")
					_unlit(body, false)
	_finish(0)


const HEAD_MESHES: Array = ["Head", "Eye_L", "Eye_R", "Teeth", "Tongue"]


func _head_or_body(node: Node, what: String) -> void:
	# "head": only the head's meshes; "body": only the rest; "": everything
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		var is_head: bool = HEAD_MESHES.has(String(m.name))
		m.visible = what == "" or (what == "head") == is_head


func _finish(code: int) -> void:
	if look != null:
		(result["notes"] as Array).append_array(look.notes)
	result["godot"] = Engine.get_version_info()
	result["adapter"] = RenderingServer.get_video_adapter_name()
	var f: FileAccess = FileAccess.open(out_dir.path_join("result.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(result, " "))
	f.close()
	quit(code if result["stills"].size() > 0 or code != 0 else 4)


func _keep_kit_materials(node: Node) -> void:
	# what the kit's person script laid over each surface, remembered: the part stills and the unlit stills put their
	# own materials over a surface and must give the kit's back afterwards, not the file's bare material
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		var kept: Array = []
		for s in range(m.mesh.get_surface_count()):
			kept.append(m.get_surface_override_material(s))
		m.set_meta("kit_materials", kept)


func _kit_material(m: MeshInstance3D, s: int) -> Material:
	if m.has_meta("kit_materials"):
		var kept: Array = m.get_meta("kit_materials")
		if s < kept.size():
			return kept[s]
	return null


func _alone(node: Node, what: String, hidden: Material) -> void:
	# "" shows everything again; "Mesh" shows only that mesh; "Mesh:Material" only that mesh's surfaces of that material
	var parts: PackedStringArray = what.split(":")
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		if String(m.name).ends_with("_shadow"):       # a hair strip's shadow twin is never a part of its own
			continue
		m.visible = what == "" or String(m.name) == parts[0]
		for s in range(m.mesh.get_surface_count()):
			m.set_surface_override_material(s, _kit_material(m, s))
			if what != "" and parts.size() > 1 and m.visible:
				var mat: Material = m.mesh.surface_get_material(s)
				if mat == null or mat.resource_name != parts[1]:
					m.set_surface_override_material(s, hidden)


func _unlit(node: Node, on: bool) -> void:
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		for s in range(m.mesh.get_surface_count()):
			if not on:
				m.set_surface_override_material(s, _kit_material(m, s))
				continue
			var mat: Material = m.mesh.surface_get_material(s)
			if mat is BaseMaterial3D:
				var u: BaseMaterial3D = (mat as BaseMaterial3D).duplicate()
				u.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				m.set_surface_override_material(s, u)


func _part_still(name: String) -> void:
	await _frames(int(inp["set"].get("settle_frames", 4)))
	var img: Image = vp.get_texture().get_image()
	img.resize(img.get_width() / 2, img.get_height() / 2, Image.INTERPOLATE_BILINEAR)
	var p: String = out_dir.path_join("parts").path_join(name + ".png")
	img.save_png(p)
	(result["parts_stills"] as Array).append(p)


func _tex(t: Texture2D) -> String:
	return "" if t == null else "%dx%d" % [t.get_width(), t.get_height()]


func _materials(node: Node) -> Array:
	var out: Array = []
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		for s in range(m.mesh.get_surface_count()):
			# the file's own material (its numbers and pictures), and what draws it when the kit has dressed it
			var mat: Material = m.mesh.surface_get_material(s)
			var drawn: Material = m.get_active_material(s)
			var row: Dictionary = {"mesh": String(m.name), "surface": s, "name": "" if mat == null else mat.resource_name,
					"class": "none" if mat == null else mat.get_class()}
			if drawn is ShaderMaterial and (drawn as ShaderMaterial).shader != null:
				row["drawn_with"] = (drawn as ShaderMaterial).shader.resource_path.get_file()
			if mat is BaseMaterial3D:
				var b: BaseMaterial3D = mat
				row.merge({"transparency": b.transparency, "cull_mode": b.cull_mode, "shading_mode": b.shading_mode,
						"albedo_color": [b.albedo_color.r, b.albedo_color.g, b.albedo_color.b, b.albedo_color.a],
						"albedo_texture": _tex(b.albedo_texture), "roughness": b.roughness,
						"roughness_texture": _tex(b.roughness_texture), "roughness_channel": b.roughness_texture_channel,
						"metallic": b.metallic, "metallic_specular": b.metallic_specular,
						"ao_enabled": b.ao_enabled, "ao_texture": _tex(b.ao_texture), "ao_light_affect": b.ao_light_affect,
						"normal_enabled": b.normal_enabled, "alpha_scissor": b.alpha_scissor_threshold,
						"texture_filter": b.texture_filter, "orm": b is ORMMaterial3D})
			out.append(row)
	return out
