extends RefCounted
## Reads what a Polysmith .glb carries beyond the engine's own import: its JSON (the extras that name the skin's extra
## pictures and what drives them, the hair's sway) and any picture inside it by its index, straight from the file.
## Godot's importer keeps a material's extras only in some versions and never loads a picture nothing in the scene
## uses; this reads them the same way in every 4.x.

var json: Dictionary = {}
var bin: PackedByteArray = PackedByteArray()
var ok: bool = false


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
	return ok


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


func texture(index: int, mipmaps: bool = true) -> ImageTexture:
	var img: Image = image(index)
	if img == null:
		return null
	if mipmaps:
		img.generate_mipmaps()
	return ImageTexture.create_from_image(img)
