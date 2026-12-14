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
@export var sway_alive: bool = true       # off where hair must hang at rest (two stills held against each other)
## Hair strips cast their shadow through a twin with a hard cut-out, as the Hair set draws them (a hashed cut-out's own
## shadow is dithered: flecks on the head). `hair_shadow_blur` is the blur the Hair set's lights use: give it to a
## game's own shadowed lights with soften_for_hair(light), or set their shadow blur to it by hand.
## Pictures compressed for the card (a folder <name>_pictures beside the file, made by Polysmith) are used in place of
## the plain ones inside the file when they are there; false reads the plain pictures only.
@export var compressed_pictures: bool = true
@export var hair_shadow_twin: bool = true
@export var hair_shadow_cut: float = 0.9
@export var hair_shadow_blur: float = 2.0
var hair_strips: int = 0                  # how many strip meshes were given a shadow twin
var kit: String = ""
var root_node: Node3D
var skin_mats: Array = []
var head_meshes: Array = []
var wrinkle_sets: Dictionary = {}
var notes: Array = []
var player: Node
var eyes_alive: Node
## The file's own scale and where the skull is, for the skin shader's light through thin parts (it is computed in the
## shader from the thin picture and the light's direction, with the skull as what can stand in the light's way).
const THROUGH_DEPTH_M: float = 0.004       # how deep light reaches into skin before it falls to 1/e, in metres
var units_per_metre: float = 1.0
var head_radius: float = 0.0
var _head_node: Node3D                     # what the skull's middle rides on (the scene, or the skeleton)
var _head_skel: Skeleton3D
var _head_bone: int = -1
var _head_local: Vector3 = Vector3.ZERO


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
	glb.use_compressed = compressed_pictures
	glb.open_file(path)
	if String(glb.compressed_note) != "":
		notes.append(String(glb.compressed_note))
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
			_swap_compressed(bm, glb)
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
				# the cornea's shift is a length at the eye: a sixth of the eyeball's own width, whatever the file's scale
				var ball: float = mesh.get_aabb().size.y
				if ball > 0.0:
					cm.set_shader_parameter("refraction_m", ball / 6.0)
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
		_hair_shadow(mi)
	# the hair's sway, the correctives, the living eyes, beside the file
	var base: String = path.get_basename()
	var skel: Skeleton3D = null
	for c in _all(scene, []):
		if c is Skeleton3D:
			skel = c
			break
	_find_head(scene, skel)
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
	_still_sway(scene)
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
		# a rig that names its bones its own way (a prefix before "Head"): the head bone by its name's sense
		bone = _head_bone_of(skel)
		if bone >= 0:
			notes.append("no bone named %s: the hair hangs under %s" % [bone_name, skel.get_bone_name(bone)])
			bone_name = skel.get_bone_name(bone)
	if bone < 0:
		notes.append("no bone %s on the body: the hair stands where it was laid" % bone_name)
		skel.add_child(hair)
		hair.transform = place
		return hair
	var att: BoneAttachment3D = BoneAttachment3D.new()
	att.bone_name = bone_name
	skel.add_child(att)
	att.add_child(hair)
	# `place` is in the body file's own space (the model's root); the skeleton may sit under it turned and scaled
	# (bones in centimetres under a scaled armature), so the hair's place goes through both
	var file_to_skel: Transform3D = Transform3D.IDENTITY
	if root_node != null and root_node.is_inside_tree() and skel.is_inside_tree():
		file_to_skel = skel.global_transform.affine_inverse() * root_node.global_transform
	hair.transform = skel.get_bone_global_rest(bone).affine_inverse() * file_to_skel * place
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
	var hglb = load(_kit().path_join("polysmith_glb.gd")).new()
	hglb.use_compressed = compressed_pictures
	hglb.open_file(hair_glb)
	if String(hglb.compressed_note) != "":
		notes.append("hair: " + String(hglb.compressed_note))
	for n in _all(hair, []):
		if n is MeshInstance3D:
			var mi: MeshInstance3D = n
			for si in range(mi.mesh.get_surface_count() if mi.mesh != null else 0):
				var m: Material = mi.get_active_material(si)
				if m is BaseMaterial3D:
					_swap_compressed(m as BaseMaterial3D, hglb)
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
			_hair_shadow(mi)
	_still_sway(hair)
	return hair


func _swap_compressed(bm: BaseMaterial3D, glb) -> void:
	## A standard material's own pictures, each given its compressed twin when the file has one beside it.
	var ct: Dictionary = glb.material_textures(String(bm.resource_name))
	if ct.has("albedo"):
		bm.albedo_texture = ct["albedo"]
	if ct.has("normal") and bm.normal_texture != null:
		bm.normal_texture = ct["normal"]
	if ct.has("orm"):
		if bm.roughness_texture != null:
			bm.roughness_texture = ct["orm"]
		if bm.metallic_texture != null:
			bm.metallic_texture = ct["orm"]
		if bm.ao_texture != null:
			bm.ao_texture = ct["orm"]


func _hair_shadow(mi: MeshInstance3D) -> void:
	## A shadow-only twin for a mesh that has cut-out hair strips: the strips' surfaces through the hard cut-out,
	## its other surfaces (a cap) as they are. The mesh itself then casts no shadow.
	if plain or not hair_shadow_twin or mi.mesh == null or mi.has_meta("polysmith_shadow_twin") or String(mi.name).ends_with("_shadow"):
		return
	var strips: Array = []
	for s in range(mi.mesh.get_surface_count()):
		var m: Material = mi.get_surface_override_material(s)
		if m is ShaderMaterial and (m as ShaderMaterial).shader == _shader("polysmith_hair.gdshader") \
				and bool((m as ShaderMaterial).get_shader_parameter("cut_out")):
			strips.append(s)
	if strips.is_empty():
		return
	var tw: MeshInstance3D = MeshInstance3D.new()
	tw.name = String(mi.name) + "_shadow"
	tw.mesh = mi.mesh
	tw.skin = mi.skin
	tw.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	for s in range(mi.mesh.get_surface_count()):
		if strips.has(s):
			var twin_mat: ShaderMaterial = ShaderMaterial.new()
			twin_mat.shader = _shader("polysmith_hair_shadow.gdshader")
			twin_mat.set_shader_parameter("albedo_tex", (mi.get_surface_override_material(s) as ShaderMaterial).get_shader_parameter("albedo_tex"))
			twin_mat.set_shader_parameter("cut", hair_shadow_cut)
			tw.set_surface_override_material(s, twin_mat)
		else:
			tw.set_surface_override_material(s, mi.get_active_material(s))
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.set_meta("polysmith_shadow_twin", true)
	mi.get_parent().add_child(tw)
	tw.transform = mi.transform
	tw.skeleton = mi.skeleton
	hair_strips += 1
	notes.append("%s: strips cast their shadow through a hard cut-out twin at %.2f (not the hash)" % [String(mi.name), hair_shadow_cut])


func soften_for_hair(l: Light3D) -> void:
	## The Hair set's light blur on a game's own shadowed light, when this person has hair strips.
	if hair_strips > 0 and l != null and l.shadow_enabled:
		l.shadow_blur = maxf(l.shadow_blur, hair_shadow_blur)


func _still_sway(under: Node) -> void:
	## sway_alive = false: every spring simulator under a node is switched off before it has moved a bone.
	if sway_alive or under == null:
		return
	for c in _all(under, []):
		if c.get_class() == "SpringBoneSimulator3D":
			c.set("active", false)
			notes.append("sway held still: %s" % String(c.get_parent().name))


func _find_head(scene: Node3D, skel: Skeleton3D) -> void:
	## The file's scale and the skull's middle and radius. A head on its own: from its two eyes (63 mm apart on a
	## person; the skull's middle lies 1.35 eye spans behind them and 0.3 above, 1.2 across). A skinned figure: from
	## its head bone and its own height, since skinned eyes are boxed in their bind space. Neither: nothing blocks
	## the light through, and the file is taken to be in metres.
	head_radius = 0.0
	var eyes: Array = []
	for c in _all(scene, []):
		if c is MeshInstance3D and (String(c.name) == "Eye_L" or String(c.name) == "Eye_R") and (c as MeshInstance3D).skin == null:
			eyes.append((c as MeshInstance3D).global_transform * (c as MeshInstance3D).get_aabb().get_center())
	if eyes.size() == 2:
		var e: float = (eyes[0] as Vector3).distance_to(eyes[1])
		if e > 0.0:
			var b: Basis = scene.global_transform.basis.orthonormalized()
			var c_world: Vector3 = (eyes[0] + eyes[1]) / 2.0 + b * (Vector3(0.0, 0.3, -1.35) * e)
			units_per_metre = e / 0.063
			head_radius = 1.2 * e
			_head_node = scene
			_head_local = scene.global_transform.affine_inverse() * c_world
	elif skel != null and skel.get_bone_count() > 3:
		# measured where the skeleton draws (a rig's own axes and units can be anything: bones in centimetres under a
		# turned, scaled armature), up being the world's
		var lo: float = INF
		var hi: float = -INF
		var xf: Transform3D = skel.global_transform
		for i in range(skel.get_bone_count()):
			var y: float = (xf * skel.get_bone_global_rest(i).origin).y
			lo = minf(lo, y)
			hi = maxf(hi, y)
		var hb: int = _head_bone_of(skel)
		var h: float = (hi - lo) * 1.06                # the crown over the top bone
		if hb >= 0 and h > 0.0:
			units_per_metre = 1.0 if (h > 1.2 and h < 2.4) else h / 1.75
			head_radius = h * 0.042
			_head_skel = skel
			_head_bone = hb
			# the skull's middle over the head bone, kept in the skeleton's own space
			_head_local = xf.basis.inverse() * Vector3(0.0, h * 0.055, h * 0.005)
			_head_node = skel
	for m in skin_mats:
		(m as ShaderMaterial).set_shader_parameter("units_per_metre", units_per_metre)
		(m as ShaderMaterial).set_shader_parameter("transmittance_depth", THROUGH_DEPTH_M * units_per_metre)
		(m as ShaderMaterial).set_shader_parameter("head_radius", head_radius)
	notes.append("skin: %.2f units a metre, light through reaches %.4f units; skull radius %.4f%s" % [units_per_metre,
			THROUGH_DEPTH_M * units_per_metre, head_radius, "" if head_radius > 0.0 else " (no head found: nothing blocks it)"])
	_head_follow()


func _head_bone_of(skel: Skeleton3D) -> int:
	for i in range(skel.get_bone_count()):
		var nm: String = skel.get_bone_name(i).to_lower()
		if nm.contains("head") and not (nm.contains("end") or nm.contains("top") or nm.contains("nub")):
			return i
	return -1


func _head_follow() -> void:
	if _head_node == null or not is_instance_valid(_head_node) or head_radius <= 0.0:
		return
	var c: Vector3
	if _head_skel != null and _head_bone >= 0:
		var pose: Transform3D = _head_skel.get_bone_global_pose(_head_bone)
		var rest: Transform3D = _head_skel.get_bone_global_rest(_head_bone)
		c = _head_skel.global_transform * (pose * (rest.affine_inverse() * (rest.origin + _head_local)))
	else:
		c = _head_node.global_transform * _head_local
	for m in skin_mats:
		(m as ShaderMaterial).set_shader_parameter("head_centre", c)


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
	if skin_mats.is_empty():
		return
	_head_follow()
	if wrinkle_sets.is_empty():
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
