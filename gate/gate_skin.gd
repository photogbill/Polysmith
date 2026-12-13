extends "res://gate_head.gd"
## Polysmith's gate, the Skin set (Phase 8, K7): skin shaded as skin, judged close, in the game engine.
##
##   <godot> --path gate --rendering-method forward_plus --script res://gate_skin.gd -- --input <input.json>
##
## The Head set's own script (gate_head.gd) is the base: reading the input, the light presets, the cameras, the stills
## and the measurements are its. This adds the skin: every surface whose material is the set's skin material is given
## subsurface scattering in skin mode (strength from the scatter picture), light through thin parts (the thin
## picture), the roughness picture it already has, and occlusion (the occlusion picture). The input names the pictures
## (written by skin.base beside its stage):
##   {"head": .glb, "body": .glb or "", "out": folder, "set": skin_sets/skin.json, "light": preset, "body_light": preset,
##    "points": {"face", "cheek_L", "forehead", "nose", "ear_L", "neck_front", "face_height_m", ...},
##    "body_points": {"face", "neck", "hand_L", "face_height_m"},
##    "skin": {"base": png, "scatter": png, "thin": png, "occlusion": png, "replace_albedo_on_body": bool}}
## A game does the same with the kit (build 8d); until then this is how the gate shows what the kit will.
##
## Build R, R0.3: the set draws through the kit's shared scene (polysmith_look_scene.gd): its light presets (the input's
## light dictionaries, from polysmith_look_presets.json), every head and body dressed by the kit's person script (the
## gate's own skin above stays only as what the kit lays its shader over), and the grey card under the set's light
## (card.png, its boxes in result.json "card") before the close-ups.


func _tex_from(path: String) -> Texture2D:
	if path == "":
		return null
	var img: Image = Image.load_from_file(path)
	if img == null:
		result["errors"].append("could not read the picture %s" % path)
		return null
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)


var skin_tex: Dictionary = {}


var file_scale_div: float = 1.0      # the joined figure is in metres already: its depth is divided back
var look                              # the kit's shared scene (R0.3)


func _environment(L: Dictionary) -> void:
	# R0.3: the light through the kit's shared scene, at the drawn model's scale (the head's file units per metre;
	# 1 for the joined figure, which is in metres); the sweep turns lights[0] as before
	if look == null:
		var kit: String = String(inp.get("kit", ""))
		var scr: Script = load(kit.path_join("polysmith_look_scene.gd")) if kit != "" else null
		if scr == null:
			result["errors"].append("the kit's shared scene was not found at " + kit)
			super._environment(L)
			return
		look = scr.new()
		look.setup(vp, cam, kit)
	look.light(L, float(inp.get("head_scale_to_file", 1.0)) / file_scale_div)
	lights.clear()
	for l in look.lights:
		lights.append({"node": l, "spec": {}})
	env_node = look.env_node


func _skin_up(node: Node, albedo: bool) -> int:
	# every surface with the skin material: skin-mode scattering, transmittance, occlusion; returns how many
	var S: Dictionary = inp["set"]
	var want: String = String(S.get("skin_material", "Skin"))
	var sc: Dictionary = S.get("scatter", {})
	var n: int = 0
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		for s in range(m.mesh.get_surface_count()):
			var mat: Material = m.mesh.surface_get_material(s)
			if not (mat is BaseMaterial3D) or mat.resource_name != want:
				continue
			var b: BaseMaterial3D = mat
			b.subsurf_scatter_enabled = true
			b.subsurf_scatter_skin_mode = true
			b.subsurf_scatter_strength = float(sc.get("strength", 1.0))
			if skin_tex.get("scatter") != null:
				b.subsurf_scatter_texture = skin_tex["scatter"]
			b.subsurf_scatter_transmittance_enabled = true
			b.subsurf_scatter_transmittance_color = _col(sc.get("transmittance_color", [1.0, 0.36, 0.24]))
			# in the head's own file units: real metres times the file's scale (the input's head_scale_to_file)
			b.subsurf_scatter_transmittance_depth = float(sc.get("transmittance_depth_m", 0.015)) * float(inp.get("head_scale_to_file", 1.0)) / float(file_scale_div)
			b.subsurf_scatter_transmittance_boost = float(sc.get("transmittance_boost", 0.0))
			if skin_tex.get("thin") != null:
				b.subsurf_scatter_transmittance_texture = skin_tex["thin"]
			if skin_tex.get("occlusion") != null:
				b.ao_enabled = true
				b.ao_texture = skin_tex["occlusion"]
				b.ao_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
				b.ao_light_affect = float(sc.get("ao_light_affect", 0.25))
			if albedo and skin_tex.get("base") != null:
				b.albedo_texture = skin_tex["base"]
			n += 1
	return n


func _skin_materials(node: Node) -> Array:
	# the materials as the engine loaded them (the Head set's list), with what makes skin skin beside each
	var rows: Array = _materials(node)
	var k: int = 0
	for mi in _meshes(node):
		var m: MeshInstance3D = mi
		for s in range(m.mesh.get_surface_count()):
			var mat: Material = m.get_active_material(s)
			if mat is BaseMaterial3D and k < rows.size():
				var b: BaseMaterial3D = mat
				(rows[k] as Dictionary).merge({"subsurf_scatter_enabled": b.subsurf_scatter_enabled,
						"subsurf_scatter_skin_mode": b.subsurf_scatter_skin_mode,
						"subsurf_scatter_strength": b.subsurf_scatter_strength,
						"subsurf_scatter_texture": _tex(b.subsurf_scatter_texture),
						"transmittance_enabled": b.subsurf_scatter_transmittance_enabled,
						"transmittance_texture": _tex(b.subsurf_scatter_transmittance_texture),
						"transmittance_depth": b.subsurf_scatter_transmittance_depth,
						"normal_texture": _tex(b.normal_texture)})
			k += 1
	return rows


func _span(spec: Dictionary, P: Dictionary) -> float:
	if spec.has("span_m"):
		return float(spec["span_m"])
	return float(spec.get("span", 1.3)) * float(P["face_height_m"])


func _run() -> void:
	var S: Dictionary = inp["set"]
	var sz: Array = S["size"]
	vp = SubViewport.new()
	vp.size = Vector2i(int(sz[0]), int(sz[1]))
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	vp.positional_shadow_atlas_size = 4096
	root.add_child(vp)
	cam = Camera3D.new()
	vp.add_child(cam)
	cam.current = true
	_environment(inp["light"])
	var SK: Dictionary = inp.get("skin", {})
	for k in ["base", "scatter", "thin", "occlusion"]:
		skin_tex[k] = _tex_from(String(SK.get(k, "")))
	await _frames(2)
	var head: Node3D = _load(String(inp["head"]))
	if head == null:
		_finish(3)
		return
	vp.add_child(head)
	var skinned: int = _skin_up(head, false)
	# build F, E3: a head packed by skin.pack (its file names `polysmith_skin`) is shaded by the engine kit itself, so
	# the gate and a game cannot drift apart; any other head keeps the gate's own skin as above
	var kit: String = String(inp.get("kit", ""))
	if kit != "" and FileAccess.file_exists(kit.path_join("polysmith_person.gd")) and look != null:
		# R0.3: every head is dressed by the kit's person script, packed or not (a head not packed by skin.pack gets
		# the kit's skin shader over its own pictures, as a game would)
		var reader = load(kit.path_join("polysmith_glb.gd")).new()
		reader.open_file(String(inp["head"]))
		var packed: bool = not (reader.extras("polysmith_skin") as Dictionary).is_empty()
		var person: Node3D = look.dress(head, String(inp["head"]), vp)
		result["kit"] = {"used": true, "folder": kit, "packed": packed, "notes": person.get("notes"),
				"skin_surfaces": (person.get("skin_mats") as Array).size()}
	else:
		result["kit"] = {"used": false, "why": "no engine kit at " + kit}
	if skinned == 0:
		result["errors"].append("no surface has the material %s: nothing was shaded as skin" % String(S.get("skin_material", "Skin")))
	await _frames(3)
	# build R, R2.1: a probe draws the packed head with the kit's skin shader's inputs switched off one at a time
	# (front and cheek), so the one input that makes a still wrong can be named from the engine's own pictures
	if inp.has("probe") and look != null:
		await _probe(head, (look.notes as Array))
		_finish(0)
		return
	result["measure"] = _measure(head)
	result["materials"] = _skin_materials(head)
	result["skin_surfaces"] = skinned
	var P: Dictionary = inp["points"]
	# R0.2: the grey card under the set's light, the head hidden, framed as the front still is
	if look != null and P.has("face") and not bool(look.current.get("no_card", false)):
		result["card"] = await look.card_still(_v3(P["face"]), _span({"span": 1.45}, P), [head], out_dir)
	for v in S["closeups"]:
		var spec: Dictionary = v
		if not P.has(String(spec["on"])):
			result["notes"].append("no point %s for %s" % [String(spec["on"]), String(spec["name"])])
			continue
		if spec.has("light"):
			_environment(spec["light"])
		_look(_v3(P[String(spec["on"])]), _span(spec, P), float(spec["azimuth_deg"]), float(spec.get("elevation_deg", 0.0)))
		await _still(String(spec["name"]), String(spec.get("what", "")))
		if spec.has("light"):
			_environment(inp["light"])
	# a light swept round a cheek: one key light, the preset's others off, eight places, one sheet
	if S.has("sweep") and P.has(String(S["sweep"]["on"])):
		var SW: Dictionary = S["sweep"]
		var one: Dictionary = (inp["light"] as Dictionary).duplicate(true)
		var keyl: Dictionary = ((one["lights"] as Array)[0] as Dictionary).duplicate(true)
		one["lights"] = [keyl]
		_environment(one)
		_look(_v3(P[String(SW["on"])]), _span(SW, P), float(SW["azimuth_deg"]), float(SW.get("elevation_deg", 0.0)))
		var panels: Array = []
		for la in SW["light_azimuths_deg"]:
			_aim(lights[0]["node"], float(la), float(SW.get("light_elevation_deg", 20.0)))
			panels.append(await _still("", ""))
		_environment(inp["light"])
		var w: int = int(sz[0]) / 2
		var h: int = int(sz[1]) / 2
		var cols: int = 4
		var rows_n: int = int(ceil(float(panels.size()) / cols))
		var sheet: Image = Image.create_empty(w * cols, h * rows_n, false, Image.FORMAT_RGBA8)
		for k in range(panels.size()):
			var p: Image = panels[k]
			p.convert(Image.FORMAT_RGBA8)
			p.resize(w, h, Image.INTERPOLATE_BILINEAR)
			sheet.blit_rect(p, Rect2i(0, 0, w, h), Vector2i((k % cols) * w, (k / cols) * h))
		var sp: String = out_dir.path_join(String(SW.get("name", "light_sweep")) + ".png")
		sheet.save_png(sp)
		result["stills"].append({"name": String(SW.get("name", "light_sweep")), "file": sp,
				"what": "one key light in eight places round the cheek"})
	head.visible = false
	# on the body: the neck's join, a hand beside the face
	var bp: String = String(inp.get("body", ""))
	if bp != "":
		var body: Node3D = _load(bp)
		if body != null:
			if inp.has("body_light") and typeof(inp["body_light"]) == TYPE_DICTIONARY:
				_environment(inp["body_light"])
			vp.add_child(body)
			file_scale_div = float(inp.get("head_scale_to_file", 1.0))
			result["skin_surfaces_body"] = _skin_up(body, bool(SK.get("replace_albedo_on_body", false)))
			if look != null:
				look.dress(body, bp, vp)          # R0.3: the body dressed by the kit too
				_environment(inp.get("body_light", inp["light"]))       # in metres now
			await _frames(3)
			result["materials_body"] = _skin_materials(body)
			var BP: Dictionary = inp["body_points"]
			for v in S.get("body_views", []):
				var spec: Dictionary = v
				if spec.has("pair"):
					var imgs: Array = []
					for q in spec["pair"]:
						var qs: Dictionary = q
						if not BP.has(String(qs["on"])):
							continue
						_look(_v3(BP[String(qs["on"])]), _span(qs, BP), float(qs["azimuth_deg"]), float(qs.get("elevation_deg", 0.0)))
						imgs.append(await _still("", ""))
					if imgs.size() == 2:
						var a: Image = imgs[0]
						var b2: Image = imgs[1]
						a.convert(Image.FORMAT_RGBA8)
						b2.convert(Image.FORMAT_RGBA8)
						var pw: int = a.get_width()
						var ph: int = a.get_height()
						var both: Image = Image.create_empty(pw * 2, ph, false, Image.FORMAT_RGBA8)
						both.blit_rect(a, Rect2i(0, 0, pw, ph), Vector2i(0, 0))
						both.blit_rect(b2, Rect2i(0, 0, pw, ph), Vector2i(pw, 0))
						both.resize(pw, ph / 2, Image.INTERPOLATE_BILINEAR)
						var pp: String = out_dir.path_join(String(spec["name"]) + ".png")
						both.save_png(pp)
						result["stills"].append({"name": String(spec["name"]), "file": pp, "what": String(spec.get("what", ""))})
					else:
						result["notes"].append("%s: a point is missing on the body" % String(spec["name"]))
					continue
				if not BP.has(String(spec["on"])):
					result["notes"].append("no body point %s for %s" % [String(spec["on"]), String(spec["name"])])
					continue
				_look(_v3(BP[String(spec["on"])]), _span(spec, BP), float(spec["azimuth_deg"]), float(spec.get("elevation_deg", 0.0)))
				await _still(String(spec["name"]), String(spec.get("what", "")))
	_finish(0)


func _white_tex() -> Texture2D:
	var img: Image = Image.create_empty(4, 4, false, Image.FORMAT_RGBA8)
	img.fill(Color(1, 1, 1, 1))
	return ImageTexture.create_from_image(img)


func _probe(head: Node3D, _notes: Array) -> void:
	## R2.1: each variant sets some of the kit skin shader's parameters, draws the front and the cheek, and puts every
	## parameter back. Variants: {"name": .., "set": {param: value | "null" | "white"}}. The first is drawn as is.
	var P: Dictionary = inp["points"]
	var mats: Array = []
	for mi in _meshes(head):
		var m: MeshInstance3D = mi
		for s in range(m.mesh.get_surface_count()):
			var om: Material = m.get_surface_override_material(s)
			if om is ShaderMaterial:
				mats.append(om)
	result["probe"] = {"skin_shader_materials": mats.size(), "variants": []}
	var views: Array = [["front", "face", 1.45, 0.0, 0.0, null], ["cheek", "cheek_L", 0.58, 30.0, 5.0, null]]
	if inp.has("probe_views"):
		# any of the set's own close-ups by name, each under its own light when it names one
		views = []
		for c in inp["set"]["closeups"]:
			if String(c["name"]) in (inp["probe_views"] as Array):
				views.append([String(c["name"]), String(c["on"]), float(c.get("span", 1.3)), float(c["azimuth_deg"]),
						float(c.get("elevation_deg", 0.0)), c.get("light", null)])
	for v in inp["probe"]:
		var spec: Dictionary = v
		var old: Array = []
		for sm in mats:
			var keep: Dictionary = {}
			for k in (spec.get("set", {}) as Dictionary):
				keep[k] = (sm as ShaderMaterial).get_shader_parameter(k)
				var val = spec["set"][k]
				if typeof(val) == TYPE_STRING and val == "null":
					val = null
				elif typeof(val) == TYPE_STRING and val == "white":
					val = _white_tex()
				(sm as ShaderMaterial).set_shader_parameter(k, val)
			old.append(keep)
		await _frames(3)
		var row: Dictionary = {"name": String(spec["name"]), "set": spec.get("set", {}), "stills": []}
		for w in views:
			if not P.has(String(w[1])):
				continue
			if w[5] != null:
				_environment(w[5])
			_look(_v3(P[String(w[1])]), _span({"span": w[2]}, P), float(w[3]), float(w[4]))
			var nm: String = "probe_%s_%s" % [String(spec["name"]), String(w[0])]
			await _still(nm, "probe: " + String(spec["name"]))
			row["stills"].append(nm)
			if w[5] != null:
				_environment(inp["light"])
		result["probe"]["variants"].append(row)
		for i in range(mats.size()):
			for k in (old[i] as Dictionary):
				(mats[i] as ShaderMaterial).set_shader_parameter(k, old[i][k])
