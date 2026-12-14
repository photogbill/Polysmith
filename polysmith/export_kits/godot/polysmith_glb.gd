extends RefCounted
## Reads what a Polysmith .glb carries beyond the engine's own import: its JSON (the extras that name the skin's extra
## pictures and what drives them, the hair's sway) and any picture inside it by its index, straight from the file.
## Godot's importer keeps a material's extras only in some versions and never loads a picture nothing in the scene
## uses; this reads them the same way in every 4.x.
##
## Pictures compressed for the card (build P): when a folder <name>_pictures lies beside <name>.glb with a
## pictures.json made for this very file (its SHA-256), `texture(index)` and `material_textures(name)` give the
## compressed picture (BC7, BC5, BC4 with its mips: a quarter of the memory or less) in place of the plain one inside
## the file. Set `use_compressed = false` before open_file to read the plain pictures only.

var json: Dictionary = {}
var bin: PackedByteArray = PackedByteArray()
var ok: bool = false
var use_compressed: bool = true
var pictures_dir: String = ""           # the folder of compressed pictures in use ("" when none)
var compressed: Dictionary = {}         # texture index (as text) -> its row of pictures.json
var compressed_materials: Dictionary = {}
var compressed_note: String = ""
var _loaded: Dictionary = {}


func open_file(path: String) -> bool:
	## var g = load(<kit>/polysmith_glb.gd).new(); g.open_file(path)
	var f: FileAccess = FileAccess.open(path, FileAccess.READ)
	if f == null:
		return false
	var data: PackedByteArray = f.get_buffer(f.get_length())
	f.close()
	if data.size() < 20 or data.decode_u32(0) != 0x46546C67:
		return false
	var at: int = 12
	while at + 8 <= data.size():
		var length: int = data.decode_u32(at)
		var kind: int = data.decode_u32(at + 4)
		var chunk: PackedByteArray = data.slice(at + 8, at + 8 + length)
		if kind == 0x4E4F534A:
			var parsed: Variant = JSON.parse_string(chunk.get_string_from_utf8())
			if typeof(parsed) == TYPE_DICTIONARY:
				json = parsed
		elif kind == 0x004E4942:
			bin = chunk
		at += 8 + length
	ok = not json.is_empty()
	if ok and use_compressed:
		_find_compressed(path)
	return ok


func _find_compressed(path: String) -> void:
	var dir: String = path.get_basename() + "_pictures"
	var f: String = dir.path_join("pictures.json")
	if not FileAccess.file_exists(f):
		return
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(f))
	if typeof(parsed) != TYPE_DICTIONARY:
		compressed_note = "pictures.json beside the file could not be read: the plain pictures are used"
		return
	if String(parsed.get("glb_sha256", "")) != FileAccess.get_sha256(path):
		compressed_note = "the compressed pictures beside the file were made for another file: the plain pictures are used"
		return
	pictures_dir = dir
	compressed = parsed.get("pictures", {})
	compressed_materials = parsed.get("materials", {})
	compressed_note = "%d pictures compressed for the card (%s MB)" % [compressed.size(), str(parsed.get("gpu_mb", "?"))]


func compressed_texture(index: int) -> Texture2D:
	## The compressed picture for a texture's index, or null (none made, or it does not load).
	var key: String = str(index)
	if pictures_dir == "" or not compressed.has(key):
		return null
	if _loaded.has(key):
		return _loaded[key]
	var t: Resource = ResourceLoader.load(pictures_dir.path_join(String((compressed[key] as Dictionary).get("file", ""))))
	_loaded[key] = t as Texture2D
	return _loaded[key]


func material_textures(material_name: String) -> Dictionary:
	## {"albedo", "normal", "orm"}: the compressed pictures of a standard material, each only when there is one.
	var out: Dictionary = {}
	var row: Variant = compressed_materials.get(material_name)
	if pictures_dir == "" or typeof(row) != TYPE_DICTIONARY:
		return out
	for k in (row as Dictionary).keys():
		var t: Texture2D = compressed_texture(int(row[k]))
		if t != null:
			out[k] = t
	return out


func extras(key: String) -> Dictionary:
	var e: Variant = json.get("extras", {})
	if typeof(e) == TYPE_DICTIONARY and (e as Dictionary).has(key):
		return e[key]
	return {}


func image(index: int) -> Image:
	## `index` is a texture's index in the file (how skin.pack and person.deliver name a picture); its image is read
	var texs: Array = json.get("textures", [])
	if index < 0 or index >= texs.size():
		return null
	var src: int = int((texs[index] as Dictionary).get("source", -1))
	var imgs: Array = json.get("images", [])
	if src < 0 or src >= imgs.size():
		return null
	var im: Dictionary = imgs[src]
	if not im.has("bufferView"):
		return null
	var bv: Dictionary = json["bufferViews"][int(im["bufferView"])]
	var o: int = int(bv.get("byteOffset", 0))
	var bytes: PackedByteArray = bin.slice(o, o + int(bv["byteLength"]))
	var img: Image = Image.new()
	var mime: String = String(im.get("mimeType", "image/png"))
	var err: int = img.load_jpg_from_buffer(bytes) if mime == "image/jpeg" else img.load_png_from_buffer(bytes)
	return img if err == OK else null


func texture(index: int, mipmaps: bool = true) -> Texture2D:
	var ct: Texture2D = compressed_texture(index)
	if ct != null:
		return ct
	var img: Image = image(index)
	if img == null:
		return null
	if mipmaps:
		img.generate_mipmaps()
	return ImageTexture.create_from_image(img)
