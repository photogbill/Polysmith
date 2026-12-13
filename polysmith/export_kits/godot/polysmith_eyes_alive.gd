extends Node
## Polysmith's living eyes at run time (block D6 of build F, the same rule as polysmith/perform/eyes.py): blinks at a
## living rate (one every 4 s on average, never closer than 1.2 s; closing in 70 ms, holding 40, opening in 110), small
## jumps of the gaze round a look-at target, the lids following the gaze. Put it under a person (polysmith_person.gd
## does) and it sets the head's blink and look shapes and turns the eye bones or nodes every frame. A performance that
## carries its own eyes (perform.sing writes them) turns this off while it plays.

@export var look_at_target: Node3D
@export var enabled: bool = true
var head_meshes: Array = []
var eyes: Array = []            # [{node or skeleton+bone, rest}]
var rng: RandomNumberGenerator = RandomNumberGenerator.new()
var t: float = 0.0
var next_blink: float = 1.0
var blink_at: float = -10.0
var gaze: Vector2 = Vector2.ZERO
var goal: Vector2 = Vector2.ZERO
var next_jump: float = 0.8

const CLOSE := 0.07
const HOLD := 0.04
const OPEN := 0.11


func setup(meshes: Array, eye_nodes: Array, seed_value: int = 7) -> void:
	head_meshes = meshes
	eyes = []
	for n in eye_nodes:
		eyes.append({"node": n, "rest": (n as Node3D).quaternion})
	rng.seed = seed_value


func _blink_value(dt: float) -> float:
	if dt < 0.0 or dt > CLOSE + HOLD + OPEN:
		return 0.0
	var x: float = dt / CLOSE if dt < CLOSE else (1.0 if dt < CLOSE + HOLD else 1.0 - (dt - CLOSE - HOLD) / OPEN)
	return x * x * (3.0 - 2.0 * x)


func _set_shape(shape: String, v: float) -> void:
	for m in head_meshes:
		var mi: MeshInstance3D = m
		var k: int = mi.find_blend_shape_by_name(shape)
		if k >= 0:
			mi.set_blend_shape_value(k, v)


func _process(delta: float) -> void:
	if not enabled:
		return
	t += delta
	if t >= next_blink:
		blink_at = t
		next_blink = t + maxf(1.2, rng.randfn(4.0, 1.3))
	if t >= next_jump:
		var size: float = rng.randf_range(0.4, 2.5)
		var ang: float = rng.randf_range(0.0, TAU)
		goal = gaze * 0.6 + Vector2(cos(ang), 0.6 * sin(ang)) * size
		next_jump = t + rng.randf_range(0.6, 2.0)
	gaze = gaze.move_toward(goal, delta * 60.0)
	var b: float = _blink_value(t - blink_at)
	var down: float = clampf(-gaze.y / 25.0, 0.0, 0.3)
	var up: float = clampf(gaze.y / 25.0, 0.0, 0.3)
	for s in ["L", "R"]:
		_set_shape("eyeBlink_" + s, clampf(b + down, 0.0, 1.0))
		_set_shape("eyeWide_" + s, up * (1.0 - b))
	for e in eyes:
		var n: Node3D = e["node"]
		var q: Quaternion = Quaternion(Vector3.UP, deg_to_rad(gaze.x)) * Quaternion(Vector3.RIGHT, deg_to_rad(-gaze.y))
		n.quaternion = (e["rest"] as Quaternion) * q
