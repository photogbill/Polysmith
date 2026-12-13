extends SceneTree
## Polysmith's gate, the Hair set (section 9.1 of the plan): the game engine judges hair, on its head.
##
##   <godot> --path gate --rendering-method forward_plus --script res://gate_hair.gd -- --input <input.json>
##
## input.json (written by polysmith/hair/gate_hair.py):
##   {"hair": "<hair .glb>", "head": "<head .glb, the same frame>", "out": "<folder>", "set": {...hair_sets/hair.json},
##    "light": {...a light preset}, "sway": {...hair_sway.json or {}},
##    "points": {"centre": xyz, "hairline": xyz, "span": f}}
##
## The hair's materials are set as a game would import them: the shell opaque with anisotropy (its direction is the
## vertex tangent, along the hair); the cards cut out by alpha hash under temporal AA (the delivery contract's hashed
## cut-out; settings in the set's "draw", recorded in the result), both sides drawn, the vertex colour's alpha
## multiplied in (the cap's soft hairline). When the file has a skeleton and the engine has spring bones
## (SpringBoneSimulator3D, 4.4 and later), each chain in hair_sway.json becomes one of its settings and the colliders its
## children, so the head turns and the wind still show the hair moving. Writes <out>/result.json: the measurements
## (triangles and surfaces per mesh, materials as loaded, spring-bone settings made) and the stills.

var inp: Dictionary = {}
var out_dir: String = ""
var vp: SubViewport
var cam: Camera3D
var lights: Array = []
var result: Dictionary = {"stills": [], "errors": [], "notes": []}
var env_node: WorldEnvironment
var springs: Array = []


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var path: String = ""
	for i in range(args.size()):
		if args[i] == "--input" and i + 1 < args.size():
			path = args[i + 1]
	var f: FileAccess = FileAccess.open(path, FileAccess.READ)
	if f == null:
		printerr("gate_hair: cannot read %s" % path)
		quit(2)
		return
	var parsed: Variant = JSON.parse_string(f.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		printerr("gate_hair: %s is not a JSON object" % path)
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
		l.directional_shadow_max_distance = float(inp["set"].get("shadow_max_distance_m", 6.0))
		l.shadow_blur = float(inp["set"].get("shadow_blur", 0.5))   # build R: the hair set softens strip shadows
		vp.add_child(l)
		_aim(l, float(spec["azimuth_deg"]), float(spec["elevation_deg"]))
		lights.append({"node": l, "spec": spec})


func _aim(l: Node3D, az: float, el: float) -> void:
	var d: Vector3 = _dir(az, el)
	var up: Vector3 = Vector3.UP if absf(d.y) < 0.98 else Vector3.FORWARD
	l.look_at_from_position(d * 50.0, Vector3.ZERO, up)


func _look(target: Vector3, span: float, az: float, el: float) -> void:
	var fov: float = float(inp["set"].get("fov_deg", 25.0))
	var dist: float = (span / 2.0) / tan(deg_to_rad(fov) / 2.0)
	cam.fov = fov
	cam.near = maxf(dist * 0.02, 0.005)
	cam.far = dist * 20.0 + 10.0
	var up: Vector3 = Vector3.UP if absf(el) < 80.0 else Vector3.FORWARD
	cam.look_at_from_position(target + _dir(az, el) * dist, target, up)


func _frames(n: int) -> void:
	for i in range(n):
		await RenderingServer.frame_post_draw


func _still(name: String, what: String, settle: int = -1) -> Image:
	await _frames(settle if settle >= 0 else int(inp["set"].get("settle_frames", 4)))
	var img: Image = vp.get_texture().get_image()
	if name != "":
		var p: String = out_dir.path_join(name + ".png")
		img.save_png(p)
		result["stills"].append({"name": name, "file": p, "what": what})
	return img


func _hair_materials(node: Node) -> Array:
	# as a game imports hair: the shell opaque with sheen along the hair, the cards cut out by hash and two-sided
	var rows: Array = []
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		for s in range(m.mesh.get_surface_count()):
			var mat: Material = m.get_active_material(s)
			if not (mat is BaseMaterial3D):
				continue
			var b: BaseMaterial3D = (mat as BaseMaterial3D).duplicate()
			var D: Dictionary = inp["set"].get("draw", {})
			b.anisotropy_enabled = true
			b.anisotropy = float(D.get("shell_anisotropy", 0.3))
			b.roughness = float(D.get("shell_roughness", 0.65))
			b.cull_mode = BaseMaterial3D.CULL_DISABLED      # a lock's underside faces the head: both sides drawn
			if String(mat.resource_name) == "HairInnerCap":
				# build R, R4.1: the dark cap under a principal person's strips: matt, no sheen, never a surface
				b.anisotropy_enabled = false
				b.roughness = 1.0
				b.metallic_specular = 0.1
			var cards: bool = String(m.name).begins_with("HairCards") or b.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED
			if cards:
				# the delivery contract (section 9.2): hashed cut-out; the gate draws it the same, with temporal AA
				b.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_HASH
				b.alpha_hash_scale = float(D.get("alpha_hash_scale", 1.0))
				b.vertex_color_use_as_albedo = true
				b.anisotropy = float(D.get("cards_anisotropy", 0.35))
				b.roughness = float(D.get("cards_roughness", 0.65))
			m.set_surface_override_material(s, b)
			if cards and bool(D.get("cards_shadow_by_scissor", true)) and not m.has_meta("shadow_proxy_made"):
				# build R: a hashed cut-out casts a dithered shadow, flecks on the head under the strips. The strips
				# cast no shadow themselves; a shadow-only twin with a hard cut-out (only each strip's solid core)
				# casts it instead, softened by the light's blur
				m.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				var tw: MeshInstance3D = MeshInstance3D.new()
				tw.name = String(m.name) + "_shadow"
				tw.mesh = m.mesh
				tw.skeleton = m.skeleton
				tw.skin = m.skin
				tw.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
				var sb: BaseMaterial3D = b.duplicate()
				sb.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
				sb.alpha_scissor_threshold = float(D.get("cards_shadow_cut", 0.9))
				for s2 in range(m.mesh.get_surface_count()):
					tw.set_surface_override_material(s2, sb)
				m.set_meta("shadow_proxy_made", true)
				m.get_parent().add_child(tw)
				tw.transform = m.transform
				result["notes"].append("%s: strips cast their shadow through a hard cut-out twin at %.2f (not the hash)" % [String(m.name), sb.alpha_scissor_threshold])
			rows.append({"mesh": String(m.name), "surface": s, "cards": cards, "transparency": b.transparency,
					"cull_mode": b.cull_mode, "anisotropy": b.anisotropy, "normal_enabled": b.normal_enabled,
					"albedo_texture": "" if b.albedo_texture == null else "%dx%d" % [b.albedo_texture.get_width(), b.albedo_texture.get_height()]})
	return rows


func _measure(node: Node) -> Dictionary:
	var by_mesh: Dictionary = {}
	var tris: int = 0
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		if String(m.name).ends_with("_shadow"):
			continue
		var t: int = 0
		for s in range(m.mesh.get_surface_count()):
			var arr: Array = m.mesh.surface_get_arrays(s)
			var idx: Variant = arr[Mesh.ARRAY_INDEX]
			if idx != null:
				t += (idx as PackedInt32Array).size() / 3
		by_mesh[String(m.name)] = {"triangles": t, "surfaces": m.mesh.get_surface_count(), "skinned": m.skin != null}
		tris += t
	return {"triangles": tris, "meshes": by_mesh}


func _springs(hair: Node, sway: Dictionary, centre: Vector3) -> void:
	if not ClassDB.class_exists("SpringBoneSimulator3D"):
		result["notes"].append("this engine has no SpringBoneSimulator3D (4.4 and later): the hair does not sway here")
		return
	var skel: Skeleton3D = null
	for c in _all(hair, []):
		if c is Skeleton3D:
			skel = c
			break
	if skel == null:
		result["notes"].append("the hair file has no skeleton: no spring bones (run hair.bones)")
		return
	var chains: Array = sway.get("chains", [])
	if chains.is_empty():
		return
	var sim: Node = ClassDB.instantiate("SpringBoneSimulator3D")
	skel.add_child(sim)
	sim.call("set_setting_count", chains.size())
	var made: Array = []
	for i in range(chains.size()):
		var ch: Dictionary = chains[i]
		if skel.find_bone(String(ch["root_bone"])) < 0 or skel.find_bone(String(ch["end_bone"])) < 0:
			result["notes"].append("chain %s: its bones are not in the skeleton" % String(ch["name"]))
			continue
		sim.call("set_root_bone_name", i, String(ch["root_bone"]))
		sim.call("set_end_bone_name", i, String(ch["end_bone"]))
		var stf: Dictionary = ch.get("stiffness", {"root": 0.8, "tip": 0.4})
		sim.call("set_stiffness", i, (float(stf["root"]) + float(stf["tip"])) / 2.0)
		sim.call("set_drag", i, float(ch.get("drag", 0.4)))
		sim.call("set_gravity", i, float(ch.get("gravity", 1.0)))
		sim.call("set_gravity_direction", i, Vector3(0, -1, 0))
		var k: float = float(sway.get("metres_per_unit", 1.0))
		sim.call("set_radius", i, float(ch.get("radius_m", 0.012)) / maxf(k, 1e-6))
		made.append(String(ch["name"]))
	# the colliders, in the hair file's frame, on the hair's own Head bone
	var cols: Array = []
	for c in sway.get("colliders", []):
		var cd: Dictionary = c
		var kind: String = String(cd.get("kind", "sphere"))
		var cls: String = "SpringBoneCollisionSphere3D" if kind == "sphere" else "SpringBoneCollisionCapsule3D"
		if not ClassDB.class_exists(cls):
			continue
		var col: Node3D = ClassDB.instantiate(cls)
		sim.add_child(col)
		col.set("radius", float(cd["radius"]))
		var at: Vector3 = Vector3.ZERO
		if kind == "sphere":
			at = _v3(cd["centre"])
		else:
			var a: Vector3 = _v3(cd["from"])
			var b: Vector3 = _v3(cd["to"])
			at = (a + b) / 2.0
			col.set("height", a.distance_to(b) + 2.0 * float(cd["radius"]))
		if skel.find_bone("Head") >= 0:
			col.set("bone_name", "Head")
			col.set("position_offset", at - centre)
		else:
			col.position = at
		cols.append(String(cd["name"]))
	springs.append(sim)
	result["springs"] = {"chains": made, "colliders": cols}


func _wind(on: bool) -> void:
	var dirn: Vector3 = Vector3(0, -1, 0)
	if on:
		dirn = _v3(inp["set"].get("wind_gravity_direction", [0.9, -1.0, 0.3])).normalized()
	for sim in springs:
		var n: int = int(sim.call("get_setting_count"))
		for i in range(n):
			sim.call("set_gravity_direction", i, dirn)


func _run() -> void:
	var S: Dictionary = inp["set"]
	var sz: Array = S["size"]
	vp = SubViewport.new()
	vp.size = Vector2i(int(sz[0]), int(sz[1]))
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	# drawn as the game draws hair (build 3b, L4): hashed cut-out settles under temporal anti-aliasing
	var D0: Dictionary = S.get("draw", {})
	vp.use_taa = bool(D0.get("taa", true))
	result["draw"] = {"cut_out": "alpha hash", "taa": vp.use_taa, "msaa_3d": "4x",
			"settle_frames": int(S.get("settle_frames", 4)), "spring_settle_frames": int(S.get("spring_settle_frames", 90)),
			"alpha_hash_scale": float(D0.get("alpha_hash_scale", 1.0))}
	vp.positional_shadow_atlas_size = 4096
	root.add_child(vp)
	cam = Camera3D.new()
	vp.add_child(cam)
	cam.current = true
	_environment(inp["light"])
	await _frames(2)
	var P: Dictionary = inp["points"]
	var centre: Vector3 = _v3(P["centre"])
	var span: float = float(P["span"])
	# one pivot at the head's middle: turning it turns the head and its hair together
	var pivot: Node3D = Node3D.new()
	vp.add_child(pivot)
	pivot.position = centre
	var head: Node3D = null
	if String(inp.get("head", "")) != "":
		head = _load(String(inp["head"]))
		if head != null:
			pivot.add_child(head)
			head.position = -centre
			var hc: Array = inp.get("head_flat_rgb", [])
			if hc.size() == 3:
				# build R: a head with no skin of its own yet, drawn in the subject's measured skin tone (flat)
				for hmi in _meshes(head):
					var hm: MeshInstance3D = hmi
					for s3 in range(hm.mesh.get_surface_count()):
						# the skin only: eyes, teeth, lashes, brows and the mouth keep their own materials
						var om: Material = hm.get_active_material(s3)
						var nm: String = (String(hm.name) + " " + (String(om.resource_name) if om != null else "")).to_lower()
						var keep: bool = false
						for w in ["eye", "iris", "cornea", "teeth", "tooth", "tongue", "lash", "brow", "mouth", "lacrimal", "occlusion", "tear"]:
							if nm.contains(w):
								keep = true
						if keep:
							continue
						var fm: StandardMaterial3D = StandardMaterial3D.new()
						fm.albedo_color = Color(float(hc[0]), float(hc[1]), float(hc[2]))
						fm.roughness = 0.55
						hm.set_surface_override_material(s3, fm)
				result["notes"].append("head drawn flat in the measured skin tone %s (it has no skin of its own yet)" % str(hc))
	var hair: Node3D = _load(String(inp["hair"]))
	if hair == null:
		_finish(3)
		return
	pivot.add_child(hair)
	hair.position = -centre
	result["materials"] = _hair_materials(hair)
	result["measure"] = _measure(hair)
	_springs(hair, inp.get("sway", {}), centre)
	await _frames(int(S.get("spring_settle_frames", 90)))
	for v in S["views"]:
		var spec: Dictionary = v
		var tgt: Vector3 = centre if String(spec.get("on", "centre")) == "centre" else _v3(P[String(spec["on"])])
		_look(tgt, float(spec.get("span", 1.0)) * span, float(spec["azimuth_deg"]), float(spec.get("elevation_deg", 0.0)))
		# build 3c, C2: a view may move the key light (a profile against the light), put back after its still
		var relit: bool = spec.has("key_light_azimuth_deg") and lights.size() > 0
		if relit:
			var ks: Dictionary = lights[0]["spec"]
			_aim(lights[0]["node"], float(spec["key_light_azimuth_deg"]),
					float(spec.get("key_light_elevation_deg", ks["elevation_deg"])))
		await _still(String(spec["name"]), String(spec.get("what", "")))
		if relit:
			var ks2: Dictionary = lights[0]["spec"]
			_aim(lights[0]["node"], float(ks2["azimuth_deg"]), float(ks2["elevation_deg"]))
	# the head turned: caught moving (the hair lags), then settled
	for t in S.get("turns", []):
		var spec: Dictionary = t
		_look(centre, float(spec.get("span", 1.1)) * span, float(spec.get("azimuth_deg", 0.0)), 0.0)
		pivot.rotation = Vector3(0, deg_to_rad(float(spec["turn_deg"])), 0)
		await _still(String(spec["name"]) + "_moving", "turned %s degrees, caught moving" % str(spec["turn_deg"]),
				int(spec.get("moving_frames", 5)))
		await _still(String(spec["name"]), "turned %s degrees, settled" % str(spec["turn_deg"]),
				int(S.get("spring_settle_frames", 90)))
		pivot.rotation = Vector3.ZERO
		await _frames(int(S.get("spring_settle_frames", 90)))
	# wind: the springs pulled sideways
	if S.has("wind"):
		var W: Dictionary = S["wind"]
		_wind(true)
		_look(centre, float(W.get("span", 1.1)) * span, float(W.get("azimuth_deg", 30.0)), 0.0)
		await _still("wind", "the springs pulled sideways (wind)", int(S.get("spring_settle_frames", 90)))
		_wind(false)
		await _frames(int(S.get("spring_settle_frames", 90)))
	# one still under a moving light
	if S.has("moving_light") and lights.size() > 0:
		var ML: Dictionary = S["moving_light"]
		var key: Dictionary = lights[0]
		var kspec: Dictionary = key["spec"]
		_look(centre, float(ML.get("span", 1.0)) * span, float(ML.get("azimuth_deg", 150.0)), 10.0)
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
	_finish(0)


func _finish(code: int) -> void:
	result["godot"] = Engine.get_version_info()
	result["adapter"] = RenderingServer.get_video_adapter_name()
	var f: FileAccess = FileAccess.open(out_dir.path_join("result.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(result, " "))
	f.close()
	quit(code if result["stills"].size() > 0 or code != 0 else 4)
