extends RefCounted
## The hair's sway on the engine's own spring bones (SpringBoneSimulator3D, Godot 4.4 and later): each chain in the
## hair's sway list (hair_sway.json, or the .glb's extras `polysmith_sway`) becomes one setting, the colliders the
## simulator's collision shapes on the head bone. The same as the gate's own (gate_hair.gd), so the two cannot differ.


func build(skel: Skeleton3D, sway: Dictionary, centre: Vector3 = Vector3.ZERO) -> Dictionary:
	var out: Dictionary = {"chains": [], "colliders": [], "notes": []}
	if skel == null:
		out["notes"].append("no skeleton: no spring bones")
		return out
	if not ClassDB.class_exists("SpringBoneSimulator3D"):
		out["notes"].append("this engine has no SpringBoneSimulator3D (4.4 and later): the hair does not sway")
		return out
	var chains: Array = sway.get("chains", [])
	if chains.is_empty():
		return out
	var sim: Node = ClassDB.instantiate("SpringBoneSimulator3D")
	skel.add_child(sim)
	sim.call("set_setting_count", chains.size())
	var k: float = float(sway.get("metres_per_unit", 1.0))
	for i in range(chains.size()):
		var ch: Dictionary = chains[i]
		if skel.find_bone(String(ch["root_bone"])) < 0 or skel.find_bone(String(ch["end_bone"])) < 0:
			out["notes"].append("chain %s: its bones are not in the skeleton" % String(ch["name"]))
			continue
		sim.call("set_root_bone_name", i, String(ch["root_bone"]))
		sim.call("set_end_bone_name", i, String(ch["end_bone"]))
		var stf: Dictionary = ch.get("stiffness", {"root": 0.8, "tip": 0.4})
		sim.call("set_stiffness", i, (float(stf["root"]) + float(stf["tip"])) / 2.0)
		sim.call("set_drag", i, float(ch.get("drag", 0.4)))
		sim.call("set_gravity", i, float(ch.get("gravity", 1.0)))
		sim.call("set_gravity_direction", i, Vector3(0, -1, 0))
		sim.call("set_radius", i, float(ch.get("radius_m", 0.012)) / maxf(k, 1e-6))
		out["chains"].append(String(ch["name"]))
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
			var cv: Array = cd["centre"]
			at = Vector3(float(cv[0]), float(cv[1]), float(cv[2]))
		else:
			var a0: Array = cd["from"]
			var b0: Array = cd["to"]
			var a: Vector3 = Vector3(float(a0[0]), float(a0[1]), float(a0[2]))
			var b: Vector3 = Vector3(float(b0[0]), float(b0[1]), float(b0[2]))
			at = (a + b) / 2.0
			col.set("height", a.distance_to(b) + 2.0 * float(cd["radius"]))
		var bone: String = String(sway.get("head_bone", "Head"))
		if skel.find_bone(bone) >= 0:
			col.set("bone_name", bone)
			col.set("position_offset", at - centre)
		else:
			col.position = at
		out["colliders"].append(String(cd["name"]))
	out["simulator"] = sim
	return out
