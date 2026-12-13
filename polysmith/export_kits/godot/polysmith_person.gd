extends Node3D
## A Polysmith person in a game, set up from its .glb alone with no hand work (block E2 of build F).
##
##   var p = load("<kit>/polysmith_person.gd").new()
##   add_child(p)
##   p.load_person("res://people/someone.glb")        # or p.apply_to(an imported scene, "res://people/someone.glb")
##
## From the file's own extras and the files Polysmith writes beside it, it: gives the skin the kit's skin shader with
## every picture named in `polysmith_skin` (pores, wrinkle sets, states, make-up and the bare face, thinness); gives the
## eyes the iris and cornea shaders and the hair the hair shader; builds the hair's sway on the engine's spring bones
## (`<name>_sway.json` or hair_sway.json beside it); runs the correctives (correctives.json beside it, the existing
## polysmith_correctives.gd); adds the living eyes; and keeps the wrinkle sets turned up by their shapes' weights every
## frame. `plain = true` gives ordinary materials instead (lower tiers, other engines), changing nothing else.
## Methods for a game: set_state(name, value) for flush, pallor, sweat, tears, grime, bruise, sun; set_makeup(0..1);
## play_performance(track, sound).

@export var plain: bool = false
@export var living_eyes: bool = true      # off where stills must hold still (the gate)
var kit: String = ""
var root_node: Node3D
var skin_mats: Array = []
var head_meshes: Array = []
var wrinkle_sets: Dictionary = {}
var notes: Array = []
var player: Node
var eyes_alive: Node


func _kit() -> String:
	if kit == "":
		kit = (get_script() as Script).resource_path.get_base_dir()
	return kit


func _all(n: Node, acc: Array) -> Array:
	acc.append(n)
	for c in n.get_children():
		_all(c, acc)
	return acc


func _meshes_ready(n: Node) -> void:
	# a scene made at run time can hold importer meshes: each becomes an ordinary mesh instance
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


func load_person(path: String) -> Node3D:
	var doc: GLTFDocument = GLTFDocument.new()
	var st: GLTFState = GLTFState.new()
	if doc.append_from_file(path, st) != OK:
		notes.append("could not read " + path)
		return null
	var n: Node = doc.generate_scene(st)
	_meshes_ready(n)
	# the coarser levels (Head_LOD1 ...) ride in the same file: the engine shows them by distance (polysmith_import.gd
	# does it for imported scenes); loaded here at run time, the full mesh is shown
	var lod := RegEx.new()
	lod.compile("_LOD[1-9][0-9]*$")
	for c in _all(n, []):
		if c is MeshInstance3D and lod.search(String(c.name)) != null:
			(c as MeshInstance3D).visible = false
	add_child(n)
	apply_to(n as Node3D, path)
	return n as Node3D


func _shader(shader_file: String) -> Shader:
	return load(_kit().path_join("shaders").path_join(shader_file)) as Shader


func apply_to(scene: Node3D, path: String) -> void:
	root_node = scene
	_kit()
	var glb = load(kit.path_join("polysmith_glb.gd")).new()
	glb.open_file(path)
	var skin_x: Dictionary = glb.extras("polysmith_skin")
	var pics: Dictionary = skin_x.get("pictures", {})
	wrinkle_sets = skin_x.get("wrinkle_sets", {}) if skin_x.get("wrinkle_sets") != null else {}
	for n in _all(scene, []):
		if not (n is MeshInstance3D):
			continue
		var mi: MeshInstance3D = n
		var mesh: Mesh = mi.mesh
		if mesh == null:
			continue
		if String(mi.name) == "Head":
			head_meshes.append(mi)
		for s in range(mesh.get_surface_count()):
			var m: Material = mi.get_active_material(s)
			if not (m is BaseMaterial3D):
				continue
			var bm: BaseMaterial3D = m
			var nm: String = String(bm.resource_name).to_lower()
			if plain:
				if nm == "skin":
					bm.subsurf_scatter_enabled = true
					bm.subsurf_scatter_skin_mode = true
					bm.subsurf_scatter_strength = 0.5
				elif nm.contains("hair"):
					bm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_HASH
					bm.anisotropy_enabled = true
					bm.anisotropy = 0.4
				continue
			if nm == "skin":
				var sm: ShaderMaterial = ShaderMaterial.new()
				sm.shader = _shader("polysmith_skin.gdshader")
				sm.set_shader_parameter("albedo_tex", bm.albedo_texture)
				sm.set_shader_parameter("normal_tex", bm.normal_texture)
				if bm.roughness_texture != null:
					sm.set_shader_parameter("orm_tex", bm.roughness_texture)
					sm.set_shader_parameter("has_orm", true)
				for key in ["pores_tile", "pores_mask", "wrinkles_a", "wrinkles_b", "states_a", "states_b"]:
					if pics.has(key):
						sm.set_shader_parameter(key, glb.texture(int(pics[key]), key != "pores_mask"))
				if pics.has("bare"):
					sm.set_shader_parameter("bare_tex", glb.texture(int(pics["bare"])))
					sm.set_shader_parameter("has_bare", true)
				if pics.has("thin_measured"):
					sm.set_shader_parameter("thin_tex", glb.texture(int(pics["thin_measured"])))
				var pores: Dictionary = skin_x.get("pores", {}) if skin_x.get("pores") != null else {}
				sm.set_shader_parameter("pores_repeat", float(pores.get("sheet_mm", 300.0)) / float(pores.get("tile_mm", 6.0)))
				mi.set_surface_override_material(s, sm)
				skin_mats.append(sm)
			elif nm == "iris":
				var im: ShaderMaterial = ShaderMaterial.new()
				im.shader = _shader("polysmith_iris.gdshader")
				im.set_shader_parameter("albedo_tex", bm.albedo_texture)
				if bm.roughness_texture != null:
					im.set_shader_parameter("orm_tex", bm.roughness_texture)
					im.set_shader_parameter("has_orm", true)
				mi.set_surface_override_material(s, im)
			elif nm == "cornea":
				var cm: ShaderMaterial = ShaderMaterial.new()
				cm.shader = _shader("polysmith_cornea.gdshader")
				mi.set_surface_override_material(s, cm)
			elif nm.contains("hair") and bm.albedo_texture != null:
				var hm: ShaderMaterial = ShaderMaterial.new()
				hm.shader = _shader("polysmith_hair.gdshader")
				hm.set_shader_parameter("albedo_tex", bm.albedo_texture)
				if bm.normal_texture != null:
					hm.set_shader_parameter("normal_tex", bm.normal_texture)
					hm.set_shader_parameter("has_normal", true)
				hm.set_shader_parameter("cut_out", bm.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED)
				mi.set_surface_override_material(s, hm)
	# the hair's sway, the correctives, the living eyes, beside the file
	var base: String = path.get_basename()
	var skel: Skeleton3D = null
	for c in _all(scene, []):
		if c is Skeleton3D:
			skel = c
			break
	# the hair beside the person (person.deliver): hung under the body's head bone, laid as the head was laid
	var hair_glb: String = path.get_base_dir().path_join("hair.glb")
	var place_json: String = path.get_base_dir().path_join("hair_place.json")
	var hair_hung: bool = false
	if skel != null and FileAccess.file_exists(hair_glb) and FileAccess.file_exists(place_json):
		hair_hung = attach_hair(skel, hair_glb, place_json) != null
	# a hair file that is part of this model (not hung beside it) sways on this model's own skeleton
	var sway: Dictionary = glb.extras("polysmith_sway")
	var sway_files: Array = [base + "_sway.json"]
	if not hair_hung:
		sway_files.append(path.get_base_dir().path_join("hair_sway.json"))
	for f in sway_files:
		if sway.is_empty() and FileAccess.file_exists(f):
			var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(f))
			if typeof(parsed) == TYPE_DICTIONARY:
				sway = parsed
	if not sway.is_empty() and skel != null:
		var r: Dictionary = load(kit.path_join("polysmith_sway.gd")).new().build(skel, sway)
		notes.append("sway: %d chains, %d colliders" % [r["chains"].size(), r["colliders"].size()])
	var corr: String = path.get_base_dir().path_join("correctives.json")
	if FileAccess.file_exists(corr) and skel != null and FileAccess.file_exists(kit.path_join("polysmith_correctives.gd")):
		var cn: Node = Node.new()
		cn.set_script(load(kit.path_join("polysmith_correctives.gd")))
		cn.set("correctives_json", corr)
		cn.set("skeleton_path", NodePath(".."))      # set before it enters the tree: its _ready reads it
		skel.add_child(cn)
		notes.append("correctives on")
	if not living_eyes:
		return
	eyes_alive = Node.new()
	eyes_alive.name = "PolysmithEyesAlive"
	eyes_alive.set_script(load(kit.path_join("polysmith_eyes_alive.gd")))
	add_child(eyes_alive)
	var eye_nodes: Array = []
	for c in _all(scene, []):
		if c is Node3D and (String(c.name) == "Eye_L" or String(c.name) == "Eye_R"):
			eye_nodes.append(c)
	eyes_alive.call("setup", head_meshes, eye_nodes)


func attach_hair(skel: Skeleton3D, hair_glb: String, place_json: String) -> Node3D:
	## The hair's own file lies on the head's file; hair_place.json says how that file was laid on the body
	## (p -> ((p - pivot) R^T + pivot) * scale + translation). The hair hangs under the body's head bone with that offset,
	## so it turns with the head; its own sway chains then run on its own skeleton.
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(place_json))
	if typeof(parsed) != TYPE_DICTIONARY:
		notes.append("hair_place.json could not be read")
		return null
	var pl: Dictionary = parsed
	var s: float = float(pl.get("scale", 1.0))
	var t: Array = pl.get("translation", [0, 0, 0])
	var basis: Basis = Basis.IDENTITY
	var c: Vector3 = Vector3.ZERO
	if pl.get("level_rotation") != null:
		var R: Array = pl["level_rotation"]
		basis = Basis(Vector3(float(R[0][0]), float(R[1][0]), float(R[2][0])),
				Vector3(float(R[0][1]), float(R[1][1]), float(R[2][1])),
				Vector3(float(R[0][2]), float(R[1][2]), float(R[2][2])))
	if pl.get("level_pivot") != null:
		var pv: Array = pl["level_pivot"]
		c = Vector3(float(pv[0]), float(pv[1]), float(pv[2]))
	var origin: Vector3 = s * c - s * (basis * c) + Vector3(float(t[0]), float(t[1]), float(t[2]))
	var place: Transform3D = Transform3D(basis.scaled(Vector3(s, s, s)), origin)
	var doc: GLTFDocument = GLTFDocument.new()
	var st: GLTFState = GLTFState.new()
	if doc.append_from_file(hair_glb, st) != OK:
		notes.append("the hair could not be read: " + hair_glb)
		return null
	var hair: Node3D = doc.generate_scene(st) as Node3D
	_meshes_ready(hair)
	var bone_name: String = String(pl.get("attach_to_body_bone", "Head"))
	var bone: int = skel.find_bone(bone_name)
	if bone < 0:
		notes.append("no bone %s on the body: the hair stands where it was laid" % bone_name)
		skel.add_child(hair)
		hair.transform = place
		return hair
	var att: BoneAttachment3D = BoneAttachment3D.new()
	att.bone_name = bone_name
	skel.add_child(att)
	att.add_child(hair)
	hair.transform = skel.get_bone_global_rest(bone).affine_inverse() * place
	notes.append("hair hung under %s" % bone_name)
	var sway_file: String = hair_glb.get_base_dir().path_join("hair_sway.json")
	var hskel: Skeleton3D = null
	for c2 in _all(hair, []):
		if c2 is Skeleton3D:
			hskel = c2
			break
	if FileAccess.file_exists(sway_file) and hskel != null:
		var sw: Variant = JSON.parse_string(FileAccess.get_file_as_string(sway_file))
		if typeof(sw) == TYPE_DICTIONARY:
			var r: Dictionary = load(_kit().path_join("polysmith_sway.gd")).new().build(hskel, sw)
			notes.append("hair sway: %d chains" % (r["chains"] as Array).size())
	for n in _all(hair, []):
		if n is MeshInstance3D:
			var mi: MeshInstance3D = n
			for si in range(mi.mesh.get_surface_count() if mi.mesh != null else 0):
				var m: Material = mi.get_active_material(si)
				if m is BaseMaterial3D and String(m.resource_name).to_lower().contains("hair") and not plain:
					var bm: BaseMaterial3D = m
					var hm: ShaderMaterial = ShaderMaterial.new()
					hm.shader = _shader("polysmith_hair.gdshader")
					hm.set_shader_parameter("albedo_tex", bm.albedo_texture)
					if bm.normal_texture != null:
						hm.set_shader_parameter("normal_tex", bm.normal_texture)
						hm.set_shader_parameter("has_normal", true)
					hm.set_shader_parameter("cut_out", bm.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED)
					mi.set_surface_override_material(si, hm)
	return hair


func set_state(state_name: String, value: float) -> void:
	for m in skin_mats:
		(m as ShaderMaterial).set_shader_parameter(state_name, clampf(value, 0.0, 1.0))


func set_makeup(value: float) -> void:
	for m in skin_mats:
		(m as ShaderMaterial).set_shader_parameter("makeup", clampf(value, 0.0, 1.0))


func play_performance(track_path: String, sound_path: String) -> Node:
	player = Node.new()
	player.set_script(load(_kit().path_join("polysmith_player.gd")))
	add_child(player)
	player.call("setup", root_node, track_path, sound_path)
	player.call("play")
	return player


func _shape_weight(names: Array) -> float:
	var w: float = 0.0
	for mi in head_meshes:
		var m: MeshInstance3D = mi
		for nm in names:
			var k: int = m.find_blend_shape_by_name(String(nm))
			if k >= 0:
				w = maxf(w, m.get_blend_shape_value(k))
	return w


func _process(_delta: float) -> void:
	if skin_mats.is_empty() or wrinkle_sets.is_empty():
		return
	var a: Vector3 = Vector3.ZERO
	var b: Vector3 = Vector3.ZERO
	for wset in wrinkle_sets.keys():
		var spec: Dictionary = wrinkle_sets[wset]
		var ch: String = String(spec.get("channel", ""))
		var w: float = _shape_weight(spec.get("shapes", []))
		var idx: int = "rgb".find(ch.right(1))
		if idx < 0:
			continue
		if ch.begins_with("a"):
			a[idx] = w
		else:
			b[idx] = w
	for m in skin_mats:
		(m as ShaderMaterial).set_shader_parameter("wrinkle_w_a", a)
		(m as ShaderMaterial).set_shader_parameter("wrinkle_w_b", b)
