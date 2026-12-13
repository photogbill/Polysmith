extends Node
## Plays a Polysmith performance (perform.sing, perform.speak, perform.face: the `perform.json` track file beside its
## model) on a person, with its sound: every frame each shape's weight (between its two frames) on every mesh that has
## it, the eye nodes or bones turned, the sound started with it. setup(model, track, sound); play(); seek(t) holds a
## moment (the gate's stills).

var model: Node
var track: Dictionary = {}
var meshes: Array = []
var eyes: Array = []
var audio: AudioStreamPlayer
var t: float = 0.0
var playing: bool = false
var fps: float = 60.0
var frames: int = 0


func setup(m: Node, track_path: String, sound_path: String) -> void:
	model = m
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(track_path))
	if typeof(parsed) == TYPE_DICTIONARY:
		track = parsed
	fps = float(track.get("fps", 60))
	frames = int(track.get("frames", 0))
	meshes = []
	for n in _all(m, []):
		if n is MeshInstance3D:
			meshes.append(n)
		if n is Node3D and (String(n.name) == "Eye_L" or String(n.name) == "Eye_R"):
			eyes.append({"node": n, "rest": (n as Node3D).quaternion})
	if sound_path != "" and FileAccess.file_exists(sound_path):
		var stream: AudioStreamWAV = AudioStreamWAV.load_from_file(sound_path)
		if stream != null:
			audio = AudioStreamPlayer.new()
			audio.stream = stream
			add_child(audio)
	for n in _all(m, []):
		if n.has_method("set") and n.get_script() != null and String(n.name) == "PolysmithEyesAlive":
			n.set("enabled", false)


func _all(n: Node, acc: Array) -> Array:
	acc.append(n)
	for c in n.get_children():
		_all(c, acc)
	return acc


func play() -> void:
	t = 0.0
	playing = true
	if audio != null:
		audio.play()


func seek(at: float) -> void:
	playing = false
	t = at
	_apply(at)


func _apply(at: float) -> void:
	var f: float = clampf(at * fps, 0.0, float(maxi(frames - 1, 0)))
	var i: int = int(floor(f))
	var u: float = f - float(i)
	var tr: Dictionary = track.get("tracks", {})
	for shape_name in tr.keys():
		var v: Array = tr[shape_name]
		if v.is_empty():
			continue
		var a: float = float(v[mini(i, v.size() - 1)])
		var b: float = float(v[mini(i + 1, v.size() - 1)])
		var w: float = lerpf(a, b, u)
		for mi in meshes:
			var m: MeshInstance3D = mi
			var k: int = m.find_blend_shape_by_name(String(shape_name))
			if k >= 0:
				m.set_blend_shape_value(k, w)
	if track.has("eyes"):
		var ey: Dictionary = track["eyes"]
		var yaw: Array = ey.get("yaw_deg", [])
		var pitch: Array = ey.get("pitch_deg", [])
		if not yaw.is_empty():
			var y: float = float(yaw[mini(i, yaw.size() - 1)])
			var p: float = float(pitch[mini(i, pitch.size() - 1)])
			var q: Quaternion = Quaternion(Vector3.UP, deg_to_rad(y)) * Quaternion(Vector3.RIGHT, deg_to_rad(-p))
			for e in eyes:
				(e["node"] as Node3D).quaternion = (e["rest"] as Quaternion) * q


func _process(delta: float) -> void:
	if not playing:
		return
	t += delta
	_apply(t)
	if t * fps >= float(frames):
		playing = false
