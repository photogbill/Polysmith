extends Node
## Polysmith's correctives at run time (plan section 9.2): put this node under a person's scene, point it at the
## Skeleton3D and the correctives.json body.correctives wrote beside the model. Every frame, after the AnimationPlayer
## has posed the skeleton, each twist and helper bone is set from the joint it watches, by the same rules Polysmith baked
## into the person's own clips (so a motion made later, or a blend of two, gets them too).
##
##   twist:  the watched bone's local rotation split into swing and twist about the limb's line; the twist bone takes
##           `share` of the twist.
##   helper: the watched bone's local rotation as features (rotation vector, its squares, 1), times `coef` (features x 6)
##           -> translation (3, metres) and a rotation vector (3): the helper's motion over the watched bone's, in a frame
##           at `pivot` (the joint at rest) with the model's axes; worked in world space, then made the helper's local
##           pose under its parent.

@export var skeleton_path: NodePath
@export_file("*.json") var correctives_json: String = ""

var sk: Skeleton3D
var rules: Dictionary = {}
var idx: Dictionary = {}


func _ready() -> void:
	sk = get_node_or_null(skeleton_path) as Skeleton3D
	var f: FileAccess = FileAccess.open(correctives_json, FileAccess.READ)
	if sk == null or f == null:
		push_warning("polysmith_correctives: no skeleton or no correctives.json")
		set_process(false)
		return
	rules = JSON.parse_string(f.get_as_text())
	for k in range(sk.get_bone_count()):
		idx[String(sk.get_bone_name(k)).replace("_", ":")] = k
		idx[String(sk.get_bone_name(k))] = k
	process_priority = 1000


func _bone(name: String) -> int:
	return int(idx.get(name, idx.get(name.replace(":", "_"), -1)))


func _local_over_rest(k: int) -> Quaternion:
	var rest: Quaternion = sk.get_bone_rest(k).basis.get_rotation_quaternion()
	return rest.inverse() * sk.get_bone_pose_rotation(k)


func _process(_dt: float) -> void:
	for r in rules.get("twist", []):
		var w: int = _bone(String(r["watches"]))
		var t: int = _bone(String(r["bone"]))
		var p: int = sk.get_bone_parent(t) if t >= 0 else -1
		if w < 0 or t < 0 or p < 0:
			continue
		var q: Quaternion = _local_over_rest(w)
		var axis_c: Vector3 = (sk.get_bone_global_rest(w).origin - sk.get_bone_global_rest(p).origin).normalized()
		axis_c = sk.get_bone_global_rest(w).basis.inverse() * axis_c
		var proj: Vector3 = axis_c * Vector3(q.x, q.y, q.z).dot(axis_c)
		var tw: Quaternion = Quaternion(proj.x, proj.y, proj.z, q.w).normalized()
		var ang: float = tw.get_angle() * float(r["share"])
		var ax_world: Vector3 = sk.get_bone_global_rest(w).basis * tw.get_axis()
		var ax_p: Vector3 = (sk.get_bone_global_rest(p).basis.inverse() * ax_world).normalized()
		sk.set_bone_pose_rotation(t, sk.get_bone_rest(t).basis.get_rotation_quaternion() * Quaternion(ax_p, ang))
	for r in rules.get("helpers", []):
		var w2: int = _bone(String(r["watches"]))
		var h: int = _bone(String(r["bone"]))
		if w2 < 0 or h < 0:
			continue
		var q2: Quaternion = _local_over_rest(w2)
		if q2.w < 0:
			q2 = -q2
		var rv: Vector3 = q2.get_axis() * q2.get_angle() if q2.get_angle() > 1e-6 else Vector3.ZERO
		var feat: Array = [rv.x, rv.y, rv.z, rv.x * rv.x, rv.y * rv.y, rv.z * rv.z, 1.0]
		var coef: Array = r["coef"]
		var y: Array = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
		for i in range(7):
			var row: Array = coef[i]
			for j in range(6):
				y[j] += float(feat[i]) * float(row[j])
		for j in range(3):
			y[j] = clampf(float(y[j]), -0.05, 0.05)
		var rot_v: Vector3 = Vector3(y[3], y[4], y[5])
		if rot_v.length() > deg_to_rad(150.0):
			rot_v = rot_v.normalized() * deg_to_rad(150.0)
		var rel: Transform3D = Transform3D(Basis(rot_v.normalized(), rot_v.length()) if rot_v.length() > 1e-9 else Basis(), Vector3(y[0], y[1], y[2]))
		# in world space (the rules are in metres, about the joint at rest, with the model's axes)
		var pv: Array = r.get("pivot", [0.0, 0.0, 0.0])
		var p0: Transform3D = Transform3D(Basis(), Vector3(float(pv[0]), float(pv[1]), float(pv[2])))
		var g: Transform3D = sk.global_transform
		var b_rest: Transform3D = g * sk.get_bone_global_rest(w2)
		var b_pose: Transform3D = g * sk.get_bone_global_pose(w2)
		var m_b: Transform3D = b_pose * b_rest.affine_inverse()
		var h_world: Transform3D = m_b * p0 * rel * p0.affine_inverse() * (g * sk.get_bone_global_rest(h))
		var pr: int = sk.get_bone_parent(h)
		var local: Transform3D = (g * sk.get_bone_global_pose(pr)).affine_inverse() * h_world
		sk.set_bone_pose_position(h, local.origin)
		sk.set_bone_pose_rotation(h, local.basis.orthonormalized().get_rotation_quaternion())
