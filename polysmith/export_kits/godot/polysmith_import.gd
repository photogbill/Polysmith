@tool
extends EditorScenePostImport
## Polysmith's import script for Godot 4 (set as the scene's import script by <name>.import_preset.json).
##
## A model from Polysmith arrives with explicit levels of detail, one node each: <name>_LOD0, <name>_LOD1 ...
## The engine's own automatic levels are switched off by the preset (they damage skinned meshes, and for things the
## explicit levels are simply what ships). This script gives each level its visibility range, from the distances in
## <name>.import_preset.json beside the source file (lod_distances_m: where each level starts, in metres).
## Collision needs nothing here: nodes ending -convcolonly and -colonly are turned into shapes by the importer itself.


func _post_import(scene: Node) -> Object:
	var src: String = get_source_file()
	var preset_path: String = src.get_basename() + ".import_preset.json"
	var dist: Array = []
	if FileAccess.file_exists(preset_path):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(preset_path))
		if typeof(parsed) == TYPE_DICTIONARY:
			dist = (parsed as Dictionary).get("lod_distances_m", [])
	var levels: Dictionary = {}
	for n in _all(scene, []):
		var nm: String = String(n.name)
		var at: int = nm.rfind("_LOD")
		if n is GeometryInstance3D and at >= 0 and nm.substr(at + 4).is_valid_int():
			levels[int(nm.substr(at + 4))] = n
	for k in levels.keys():
		var g: GeometryInstance3D = levels[k]
		var begin: float = float(dist[k]) if k < dist.size() else 0.0
		var end: float = float(dist[k + 1]) if k + 1 < dist.size() and levels.has(k + 1) else 0.0
		g.visibility_range_begin = begin
		g.visibility_range_end = end
	return scene


func _all(n: Node, acc: Array) -> Array:
	acc.append(n)
	for c in n.get_children():
		_all(c, acc)
	return acc
