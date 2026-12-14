extends RefCounted
## One way of drawing (build R, R0.3): the scene, the light presets, the grey card and the dressing of a model by the
## kit's own person script, shared by the kit's test project and every gate set, so the gate and a game cannot drift
## apart. A set draws through it like this:
##
##   var look = load(kit.path_join("polysmith_look_scene.gd")).new()
##   look.setup(viewport, camera, kit)                # reads polysmith_look_presets.json beside this script
##   look.light("kit", units_per_metre)               # or any preset by name, or a game's own preset as a dictionary
##   var p: Dictionary = look.load_dressed(glb, viewport)   # {"person", "model"}: the kit's person script set it up
##   var f: Dictionary = look.face_frame(p["model"])  # {"target", "span"} from its eyes
##   look.look(f["target"], f["span"], 0.0, 0.0)      # azimuth 0 is in front of the face (+Z), positive to its left
##   var card: Dictionary = await look.card_still(f["target"], f["span"], [p["model"]], out_folder)
##
## The card still: an 18% grey card and a skin patch (the ColorChecker's light skin) facing the camera under the set's
## light, the models hidden; its boxes in pixels go to Polysmith, which fails the set when the card does not read middle
## grey (polysmith/look/picture.py). Sizes: `units_per_metre` is how many of the model file's units make a metre (a head
## at its template's scale is not in metres); shadows reach and the card's size follow it.

const PRESETS_FILE := "polysmith_look_presets.json"
const CARD_SRGB := 0.4613                 # 0.18 linear: middle grey
const PATCH_SRGB := Color8(194, 150, 130) # the ColorChecker's light skin

var kit: String = ""
var vp: SubViewport
var cam: Camera3D
var env_node: WorldEnvironment
var lights: Array = []
var presets: Dictionary = {}
var current: Dictionary = {}
var units: float = 1.0
var fov: float = 25.0
var notes: Array = []
var hold_hair_still: bool = false      # true: a dressed person's hair hangs at rest (its springs off), for stills held
#                                        against each other (look.parity); the sets that show hair moving leave it false


func setup(viewport: SubViewport, camera: Camera3D, kit_folder: String) -> void:
	vp = viewport
	cam = camera
	kit = kit_folder
	var pf: String = kit.path_join(PRESETS_FILE)
	if FileAccess.file_exists(pf):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(pf))
		if typeof(parsed) == TYPE_DICTIONARY:
			presets = parsed.get("presets", {})
	if presets.is_empty():
		notes.append("no light presets at " + pf)


func preset(p: Variant) -> Dictionary:
	if typeof(p) == TYPE_DICTIONARY:
		return p
	return presets.get(String(p), {})


func _col(a: Variant) -> Color:
	var v: Array = a
	return Color(float(v[0]), float(v[1]), float(v[2]))


func _dir(az_deg: float, el_deg: float) -> Vector3:
	var az: float = deg_to_rad(az_deg)
	var el: float = deg_to_rad(el_deg)
	return Vector3(sin(az) * cos(el), sin(el), cos(az) * cos(el))


func light(p: Variant, units_per_metre: float = 1.0) -> Dictionary:
	## The preset's environment and lights, replacing any before. Returns the preset used ({} when unknown).
	var L: Dictionary = preset(p)
	units = units_per_metre
	for l in lights:
		(l as Node).queue_free()
	lights.clear()
	if env_node != null:
		env_node.queue_free()
		env_node = null
	if L.is_empty():
		notes.append("no light preset %s" % str(p))
		return L
	current = L
	var env: Environment = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = _col(L.get("background", [0.35, 0.36, 0.38]))
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	var amb: Dictionary = L.get("ambient", {})
	env.ambient_light_color = _col(amb.get("color", [1, 1, 1]))
	env.ambient_light_energy = float(amb.get("energy", 0.3))
	match String(L.get("tonemap", "agx")):
		"agx":
			env.tonemap_mode = Environment.TONE_MAPPER_AGX
			if L.has("contrast"):
				env.tonemap_agx_contrast = float(L["contrast"])
			if L.has("white"):
				env.tonemap_agx_white = float(L["white"])
		"aces":
			env.tonemap_mode = Environment.TONE_MAPPER_ACES
		"filmic":
			env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
		_:
			env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	env.tonemap_exposure = float(L.get("exposure", 1.0))
	env_node = WorldEnvironment.new()
	env_node.environment = env
	vp.add_child(env_node)
	for d in L.get("lights", []):
		var spec: Dictionary = d
		var l: DirectionalLight3D = DirectionalLight3D.new()
		l.light_color = _col(spec.get("color", [1, 1, 1]))
		l.light_energy = float(spec.get("energy", 1.0))
		l.shadow_enabled = bool(spec.get("shadow", false))
		l.directional_shadow_max_distance = float(L.get("shadow_max_distance_m", 4.0)) * units
		if spec.has("shadow_blur"):
			l.shadow_blur = float(spec["shadow_blur"])
		vp.add_child(l)
		aim(l, float(spec.get("azimuth_deg", 0.0)), float(spec.get("elevation_deg", 0.0)))
		lights.append(l)
	return L


func aim(l: Node3D, az: float, el: float) -> void:
	var d: Vector3 = _dir(az, el)
	l.look_at_from_position(d * 20.0 * maxf(units, 1.0), Vector3.ZERO, Vector3.UP if absf(d.y) < 0.98 else Vector3.FORWARD)


func _all(n: Node, acc: Array) -> Array:
	acc.append(n)
	for c in n.get_children():
		_all(c, acc)
	return acc


func dress(model: Node3D, glb_path: String, parent: Node) -> Node3D:
	## The kit's person script set over a model already in the scene (its shaders, the hair beside it, no living eyes:
	## stills must hold still). Returns the person node.
	var person: Node3D = Node3D.new()
	person.set_script(load(kit.path_join("polysmith_person.gd")))
	person.set("living_eyes", false)
	person.set("sway_alive", not hold_hair_still)
	parent.add_child(person)
	person.call("apply_to", model, glb_path)
	notes.append_array(person.get("notes") as Array)
	soften(person)
	return person


func load_dressed(glb_path: String, parent: Node) -> Dictionary:
	## A .glb loaded by the kit's person script, as a game loads it. {"person", "model"} ({} when it could not be read).
	var person: Node3D = Node3D.new()
	person.set_script(load(kit.path_join("polysmith_person.gd")))
	person.set("living_eyes", false)
	person.set("sway_alive", not hold_hair_still)
	parent.add_child(person)
	var model: Node3D = person.call("load_person", glb_path)
	notes.append_array(person.get("notes") as Array)
	if model == null:
		return {}
	soften(person)
	return {"person": person, "model": model}


func soften(person: Node) -> void:
	## Hair strips under this scene's lights: the Hair set's own blur on every shadowed light (the person script's
	## hair_shadow_blur), so the kit's project and the gate cast one shadow.
	if int(person.get("hair_strips")) > 0:
		for l in lights:
			person.call("soften_for_hair", l)
		notes.append("hair strips: shadowed lights blur %.1f" % float(person.get("hair_shadow_blur")))


func skeleton_of(n: Node) -> Skeleton3D:
	for c in _all(n, []):
		if c is Skeleton3D:
			return c
	return null


func bone_box(sk: Skeleton3D) -> AABB:
	var box: AABB = AABB()
	for i in range(sk.get_bone_count()):
		var p: Vector3 = sk.global_transform * sk.get_bone_global_pose(i).origin
		box = AABB(p, Vector3.ZERO) if i == 0 else box.expand(p)
	return box


func bone_named(sk: Skeleton3D, word: String, avoid: Array = []) -> int:
	for i in range(sk.get_bone_count()):
		var n: String = sk.get_bone_name(i).to_lower()
		if n.contains(word) and not avoid.any(func(a): return n.contains(a)):
			return i
	return -1


func box_of(n: Node) -> AABB:
	## The model's box from its visible meshes. A skinned mesh's own box is in its bind space, which can be another
	## scale than where its skeleton draws it (a figure measured at 3 mm tall): when a skeleton's bones disagree with
	## the meshes' box by more than half, the bones' box is used, grown to the skin round them.
	var box: AABB = AABB()
	var first: bool = true
	for c in _all(n, []):
		if c is MeshInstance3D and (c as MeshInstance3D).visible:
			var b: AABB = (c as MeshInstance3D).global_transform * (c as MeshInstance3D).get_aabb()
			box = b if first else box.merge(b)
			first = false
	var sk: Skeleton3D = skeleton_of(n)
	if sk != null and sk.get_bone_count() > 3:
		var bb: AABB = bone_box(sk)
		# a whole figure (a skeleton with hips or a spine) is always boxed by its skeleton: with hair hung on its head the
		# meshes' box is the hair's own, near enough the figure's height to pass the old test (0.85 against 1.6;
		# the face was framed three times too close, build P)
		var figure: bool = bone_named(sk, "hip") >= 0 or bone_named(sk, "spine") >= 0 or bone_named(sk, "pelvis") >= 0
		if bb.size.y > 0.0 and (figure or box.size.y < bb.size.y * 0.5 or box.size.y > bb.size.y * 2.0):
			var h: float = bb.size.y
			bb = bb.grow(h * 0.06)
			bb.size.y += h * 0.06          # the crown over the head's top bone
			if box.size.y < bb.size.y * 0.5 or box.size.y > bb.size.y * 2.0:
				notes.append("the meshes' box (%.3f high) disagrees with the skeleton's (%.3f): the skeleton's is used" % [box.size.y, h])
			return bb
	return box


func face_frame(model: Node) -> Dictionary:
	## The face from its eyes: the point between them lowered by 0.45 eye spans, and 2.3 x 1.45 eye spans across the
	## picture's height (the kit's own framing). When the eyes cannot be trusted (skinned eyes measured in their bind
	## space), the head bone; without either, the top of the model's box.
	var eyes: Array = []
	for c in _all(model, []):
		if c is MeshInstance3D and (String(c.name) == "Eye_L" or String(c.name) == "Eye_R"):
			eyes.append((c as MeshInstance3D).global_transform * (c as MeshInstance3D).get_aabb().get_center())
	var b: AABB = box_of(model)
	if eyes.size() == 2:
		var e: float = (eyes[0] as Vector3).distance_to(eyes[1])
		var sk0: Skeleton3D = skeleton_of(model)
		var whole: bool = sk0 != null and b.size.y > 0.0
		if not whole or (e > b.size.y * 0.015 and e < b.size.y * 0.08 and b.has_point((eyes[0] + eyes[1]) / 2.0)):
			return {"target": (eyes[0] + eyes[1]) / 2.0 - Vector3(0, 0.45, 0) * e, "span": 2.3 * e * 1.45, "eye_span": e}
		notes.append("the eyes measured %.4f apart on a figure %.3f high: framed from the head bone instead" % [e, b.size.y])
	var sk: Skeleton3D = skeleton_of(model)
	if sk != null:
		var hb: int = bone_named(sk, "head", ["end", "top", "nub"])
		if hb >= 0:
			var hp: Vector3 = sk.global_transform * sk.get_bone_global_pose(hb).origin
			var h: float = b.size.y
			return {"target": hp + Vector3(0, h * 0.045, h * 0.02), "span": h * 0.15, "eye_span": h * 0.037}
	return {"target": b.get_center() + Vector3(0, b.size.y * 0.42, 0), "span": b.size.y * 0.13, "eye_span": 0.0}


func look(target: Vector3, span: float, az: float, el: float, fov_deg: float = -1.0) -> void:
	## A camera holding `span` across the picture's height at the field of view, looking at target.
	if fov_deg > 0.0:
		fov = fov_deg
	var dist: float = (span / 2.0) / tan(deg_to_rad(fov) / 2.0)
	cam.fov = fov
	cam.near = maxf(dist * 0.02, 0.0005)
	cam.far = dist * 20.0 + 10.0 * maxf(units, 1.0)
	cam.look_at_from_position(target + _dir(az, el) * dist, target, Vector3.UP)


func frames(n: int) -> void:
	for i in range(n):
		await RenderingServer.frame_post_draw


func _quad(size: Vector2, colour: Color) -> MeshInstance3D:
	var q: QuadMesh = QuadMesh.new()
	q.size = size
	var m: StandardMaterial3D = StandardMaterial3D.new()
	m.albedo_color = colour
	m.roughness = 1.0
	m.metallic = 0.0
	m.metallic_specular = 0.0
	var mi: MeshInstance3D = MeshInstance3D.new()
	mi.mesh = q
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


func card_still(target: Vector3, span: float, hide: Array, out_folder: String, name: String = "card") -> Dictionary:
	## The grey card and the skin patch, side by side, facing the camera straight from the front at target, the given
	## nodes hidden; drawn under the current light and saved as <name>.png. Returns {"file", "card_box", "patch_box",
	## "preset"} (boxes in pixels: x0, y0, x1, y1).
	var shown: Array = []
	for n in hide:
		if n is Node3D and (n as Node3D).visible:
			(n as Node3D).visible = false
			shown.append(n)
	var w: float = span * 0.38
	var card: MeshInstance3D = _quad(Vector2(w, w), Color(CARD_SRGB, CARD_SRGB, CARD_SRGB))
	var patch: MeshInstance3D = _quad(Vector2(w * 0.6, w * 0.6), PATCH_SRGB)
	vp.add_child(card)
	vp.add_child(patch)
	card.global_position = target + Vector3(-w * 0.6, 0, 0)
	patch.global_position = target + Vector3(w * 0.55, 0, 0)
	# build P, P0.5: a second skin patch turned to face the key light squarely. The card and the first patch face the
	# camera, so they say what the camera's exposure is; skin that faces the key (the back of a lit hand, a brow)
	# takes the key's whole strength, and a preset that clips it to white is the preset's fault, not the skin's.
	var key_patch: MeshInstance3D = null
	var key_dir: Vector3 = Vector3.ZERO
	for l in lights:
		if (l as Light3D).shadow_enabled or key_dir == Vector3.ZERO:
			key_dir = (l as Node3D).global_transform.basis.z.normalized()      # toward the light
			if (l as Light3D).shadow_enabled:
				break
	if key_dir != Vector3.ZERO and key_dir.dot(Vector3(0, 0, 1)) > 0.25:
		key_patch = _quad(Vector2(w * 0.6, w * 0.6), PATCH_SRGB)
		vp.add_child(key_patch)
		var kp: Vector3 = target + Vector3(0, w * 0.95, 0)
		key_patch.look_at_from_position(kp, kp - key_dir, Vector3.UP if absf(key_dir.y) < 0.98 else Vector3.FORWARD)
	look(target, span, 0.0, 0.0)
	await frames(6)
	var img: Image = vp.get_texture().get_image()
	var p: String = out_folder.path_join(name + ".png")
	img.save_png(p)
	var out: Dictionary = {"file": p, "card_box": _box(card, w, w), "patch_box": _box(patch, w * 0.6, w * 0.6),
			"preset": String(current.get("name", ""))}
	if key_patch != null:
		# its middle, a fifth of its side each way (it is seen at an angle: its own outline is not a box)
		var kc: Vector2 = cam.unproject_position(key_patch.global_position)
		var edge: Vector2 = cam.unproject_position(key_patch.global_position + Vector3(0, w * 0.06, 0))
		var hw: float = maxf(absf(edge.y - kc.y), 3.0)
		out["key_patch_box"] = [kc.x - hw, kc.y - hw, kc.x + hw, kc.y + hw]
		key_patch.queue_free()
	card.queue_free()
	patch.queue_free()
	for n in shown:
		(n as Node3D).visible = true
	await frames(2)
	return out


func _box(mi: MeshInstance3D, w: float, h: float) -> Array:
	var c: Vector3 = mi.global_position
	var a: Vector2 = cam.unproject_position(c + Vector3(-w / 2.0, h / 2.0, 0))
	var b: Vector2 = cam.unproject_position(c + Vector3(w / 2.0, -h / 2.0, 0))
	return [minf(a.x, b.x), minf(a.y, b.y), maxf(a.x, b.x), maxf(a.y, b.y)]
