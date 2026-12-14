extends "res://gate_head.gd"
## Polysmith's gate, the Person set (build F, G2) and the cast sheet (H4): the whole figure as a game shows it, set up
## by the engine kit itself (its person script: the skin, eyes and hair shaders, the hair hung on the head bone with
## its springs, the correctives), under the set's light preset.
##
##   <godot> --path gate --rendering-method forward_plus --script res://gate_person.gd -- --input <input.json>
##
## input.json (written by polysmith/ops_person.py):
##   {"mode": "person" | "cast", "out": folder, "set": person_sets/person.json, "light": {...preset},
##    "kit": the kit's folder, "people": [{"glb", "label", "track": perform.json or "", "sound": wav or ""}]}
## Person: full length (front, three-quarter), waist up, the face close at 1920x1080 (front, three-quarter, profile),
## the neck and shoulders close, the head turned left with the hair moving (caught moving and settled), a walk toward
## the camera (when the file has a walk), and the sung line on the figure (three moments). Cast: every person side by
## side at one scale under one light, front and three-quarter, full length and the faces in a row.
## Writes <out>/result.json (the stills, the kit's notes, every person's height in the engine) and the stills.
## Build R, R0.3: drawn through the kit's shared scene (polysmith_look_scene.gd: its light presets, its dressing by the
## kit's person script, its grey card, card.png); R0.2/R0.6: each hand close under the same light (hand_left_close,
## hand_right_close) so Polysmith can hold the hands' tone against the face's.

var people: Array = []


func _environment(L: Dictionary) -> void:
	if look == null:
		var kit: String = String(inp.get("kit", ""))
		var scr: Script = load(kit.path_join("polysmith_look_scene.gd")) if kit != "" else null
		if scr == null:
			result["errors"].append("the kit's shared scene was not found at " + kit)
			super._environment(L)
			return
		look = scr.new()
		look.setup(vp, cam, kit)
	look.light(L, 1.0)                    # a delivered person is in metres
	lights.clear()
	for l in look.lights:
		lights.append({"node": l, "spec": {}})
	env_node = look.env_node


func _hand(sk: Skeleton3D, side: String) -> Variant:
	# the hand bone's place: a bone named for a hand on that side (hand_l, LeftHand, hand.L ...)
	for i in range(sk.get_bone_count()):
		var n: String = sk.get_bone_name(i).to_lower()
		if not n.contains("hand"):
			continue
		var left: bool = n.contains("left") or n.ends_with("_l") or n.ends_with(".l") or n.begins_with("l_")
		var right: bool = n.contains("right") or n.ends_with("_r") or n.ends_with(".r") or n.begins_with("r_")
		if (side == "left" and left) or (side == "right" and right):
			return sk.global_transform * sk.get_bone_global_pose(i).origin
	return null


func _figure_box(n: Node) -> AABB:
	var box: AABB = AABB()
	var first: bool = true
	for c in _all(n, []):
		if c is MeshInstance3D and (c as MeshInstance3D).visible:
			var b: AABB = (c as MeshInstance3D).global_transform * (c as MeshInstance3D).get_aabb()
			box = b if first else box.merge(b)
			first = false
	return box


func _eyes_of(n: Node) -> Array:
	var e: Array = []
	for c in _all(n, []):
		if c is MeshInstance3D and (String(c.name) == "Eye_L" or String(c.name) == "Eye_R"):
			e.append((c as MeshInstance3D).global_transform * (c as MeshInstance3D).get_aabb().get_center())
	return e


func _load_person(spec: Dictionary) -> Dictionary:
	# R0.3: loaded and dressed by the shared scene (the kit's person script, as a game loads it)
	var d: Dictionary = look.load_dressed(String(spec["glb"]), vp) if look != null else {}
	if d.is_empty():
		result["errors"].append("the kit could not load " + String(spec["glb"]))
		return {}
	result["notes"].append("%s: %s" % [String(spec.get("label", "")), str(d["person"].get("notes"))])
	return {"person": d["person"], "model": d["model"], "spec": spec}


func _skeleton(n: Node) -> Skeleton3D:
	for c in _all(n, []):
		if c is Skeleton3D:
			return c
	return null


func _anim_player(n: Node) -> AnimationPlayer:
	for c in _all(n, []):
		if c is AnimationPlayer:
			return c
	return null


func _run() -> void:
	var S: Dictionary = inp["set"]
	var sz: Array = S.get("size", [1920, 1080])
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
	await _frames(2)
	var kit: String = String(inp.get("kit", ""))
	if kit == "" or not FileAccess.file_exists(kit.path_join("polysmith_person.gd")):
		result["errors"].append("no engine kit at " + kit)
		_finish(3)
		return
	for spec in inp.get("people", []):
		var p: Dictionary = _load_person(spec)
		if not p.is_empty():
			people.append(p)
	if people.is_empty():
		_finish(3)
		return
	await _frames(4)
	if String(inp.get("mode", "person")) == "cast":
		await _cast()
	else:
		await _person(people[0])
	_finish(0)


func _cast() -> void:
	# side by side, one scale, one light: each person's feet at y = 0, spaced by the widest
	var gap: float = 0.0
	for p in people:
		var b: AABB = _figure_box(p["model"])
		gap = maxf(gap, maxf(b.size.x, 0.5))
	var heights: Array = []
	for i in range(people.size()):
		var m: Node3D = people[i]["model"]
		var b: AABB = _figure_box(m)
		m.global_position += Vector3((i - (people.size() - 1) / 2.0) * gap * 1.15 - b.get_center().x, -b.position.y, -b.get_center().z)
		heights.append({"label": String(people[i]["spec"].get("label", "")), "height_m": snappedf(b.size.y, 0.001)})
	result["heights"] = heights
	await _frames(3)
	var all_box: AABB = _figure_box(people[0]["model"])
	for p in people:
		all_box = all_box.merge(_figure_box(p["model"]))
	_look(all_box.get_center(), maxf(all_box.size.y * 1.1, all_box.size.x * 0.6), 0.0, 0.0)
	await _still("cast_front", "everyone, one scale, one light")
	_look(all_box.get_center(), maxf(all_box.size.y * 1.1, all_box.size.x * 0.6), 30.0, 0.0)
	await _still("cast_three_quarter", "everyone from the three-quarter")
	var faces: Vector3 = all_box.get_center() + Vector3(0, all_box.size.y * 0.42, 0)
	_look(faces, all_box.size.y * 0.25, 0.0, 0.0)
	await _still("cast_faces", "the faces in a row (skin, light and detail side by side)")


func _person(p: Dictionary) -> void:
	var m: Node3D = p["model"]
	# R0.3: the figure's box and the face's framing are the shared scene's (a skinned figure measured by its meshes' bind
	# space came out 3 mm tall on its first draw, and every still was a close-up of its clothes)
	var box: AABB = look.box_of(m) if look != null else _figure_box(m)
	var h: float = box.size.y
	result["height_m"] = snappedf(h, 0.001)
	var face: Vector3 = box.get_center() + Vector3(0, h * 0.42, 0)
	var span: float = h * 0.13
	if look != null:
		var fr: Dictionary = look.face_frame(m)
		face = fr["target"]
		span = fr["span"]
	else:
		var eyes: Array = _eyes_of(m)
		if eyes.size() == 2:
			face = (eyes[0] + eyes[1]) / 2.0 - Vector3(0, 0.45, 0) * (eyes[0] as Vector3).distance_to(eyes[1])
			span = 2.3 * (eyes[0] as Vector3).distance_to(eyes[1]) * 1.45
	# build Q2: where the head bone is now, so a later still can follow the face once a clip or a performance has moved
	# the figure (the sung line's stills were framed where the face had been and showed a forehead, never the mouth)
	var sk_face: Skeleton3D = _skeleton(m)
	var hb_face: int = look.bone_named(sk_face, "head", ["end", "top", "nub"]) if (look != null and sk_face != null) else -1
	var head_was: Vector3 = (sk_face.global_transform * sk_face.get_bone_global_pose(hb_face).origin) if hb_face >= 0 else Vector3.ZERO
	# R0.2: the grey card under the set's light at the face, the figure hidden
	if look != null and not bool(look.current.get("no_card", false)):
		result["card"] = await look.card_still(face, span, [m], out_dir)
	result["notes"].append_array(look.notes if look != null else [])
	_look(box.get_center(), h * 1.08, 0.0, 0.0)
	await _still("full_length_front", "full length, front")
	_look(box.get_center(), h * 1.08, 35.0, 0.0)
	await _still("full_length_three_quarter", "full length, three-quarter")
	_look(box.get_center() + Vector3(0, h * 0.22, 0), h * 0.55, 20.0, 0.0)
	await _still("waist_up", "waist up")
	for v in [["face_front", 0.0], ["face_three_quarter", 35.0], ["face_profile", 90.0]]:
		_look(face, span, float(v[1]), 0.0)
		await _still(String(v[0]), "the face close (1080p), beside the portrait on the page")
	_look(face - Vector3(0, span * 0.9, 0), span * 1.3, 25.0, 5.0)
	await _still("neck_shoulders_close", "the neck's join and the shoulders, close")
	# R0.2/R0.6: each hand close, from the front, under the same light: one tone face to hands is held on these
	var skh: Skeleton3D = _skeleton(m)
	for side in ["left", "right"]:
		var hp: Variant = _hand(skh, side) if skh != null else null
		if hp == null:
			result["notes"].append("no %s hand bone: its close-up was not drawn" % side)
			continue
		_look(hp, span * 0.9, 0.0, 10.0)
		await _still("hand_%s_close" % side, "the %s hand close, the face's light" % side)
	# the head turned with the hair moving: the head bone turned over a third of a second, caught, then settled
	var sk: Skeleton3D = _skeleton(m)
	var hb: int = -1
	if sk != null:
		hb = sk.find_bone("Head") if sk.find_bone("Head") >= 0 else (look.bone_named(sk, "head", ["end", "top", "nub"]) if look != null else -1)
	if sk != null and hb >= 0:
		var rest: Quaternion = sk.get_bone_pose_rotation(hb)
		for i in range(20):
			var t: float = float(i + 1) / 20.0
			sk.set_bone_pose_rotation(hb, rest * Quaternion(Vector3.UP, deg_to_rad(35.0) * t))
			await _frames(1)
		_look(face, span * 1.6, 0.0, 0.0)
		await _still("head_turn_moving", "the head turned left, the hair caught moving")
		await _frames(60)
		await _still("head_turn_settled", "the head turned left, the hair settled")
		sk.set_bone_pose_rotation(hb, rest)
		await _frames(30)
	else:
		result["notes"].append("no Head bone: the head turn was not drawn")
	# a walk toward the camera, when the file carries one
	var ap: AnimationPlayer = _anim_player(m)
	var walk: String = ""
	if ap != null:
		for a in ap.get_animation_list():
			if String(a).to_lower().contains("walk"):
				walk = String(a)
				break
	if walk != "":
		ap.play(walk)
		for i in range(3):
			ap.seek(float(i) * ap.current_animation_length / 3.0 + 0.05, true)
			_look(box.get_center(), h * 1.15, 0.0, 0.0)
			await _still("walk_%d" % i, "walking toward the camera: " + walk)
		ap.stop()
	else:
		result["notes"].append("the file has no walk: the walk was not drawn")
	result["notes"].append("a hand beside the face is not drawn by this set yet (it needs a pose the file does not carry)")
	# the sung line on the joined figure
	var track: String = String(p["spec"].get("track", ""))
	if track != "" and FileAccess.file_exists(track):
		var pl: Node = p["person"].call("play_performance", track, String(p["spec"].get("sound", "")))
		for at in [0.8, 2.0, 5.0]:
			pl.call("seek", at)
			await _frames(2)
			var face_now: Vector3 = face
			if hb_face >= 0:
				face_now = face + (sk_face.global_transform * sk_face.get_bone_global_pose(hb_face).origin) - head_was
			_look(face_now, span * 1.2, 15.0, 0.0)
			await _still("sing_%s" % str(at).replace(".", "_"), "the sung line on the joined figure")
			if is_equal_approx(float(at), 2.0):
				# the same moment from a gameplay distance: what a player sees of a sung line
				_look(face_now - Vector3(0, h * 0.2, 0), h * 0.55, 20.0, 0.0)
				await _still("sing_waist_up", "the sung line from a gameplay distance (waist up)")
	else:
		result["notes"].append("no performance beside the file: the sung line was not drawn")
