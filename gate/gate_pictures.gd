extends SceneTree
## Pictures compressed for the graphics card, by the game engine's own encoders (build P, P0.10).
##
##   <godot> --path gate --rendering-method forward_plus --script res://gate_pictures.gd -- --input <input.json>
##
## input.json (written by polysmith/export_kits/pictures.py):
##   {"glb": a .glb, "kit": the kit's folder (its polysmith_glb.gd reads the file's pictures), "out": a folder,
##    "pictures": [{"index": a texture's index in the file, "role": "colour" | "packed" | "normal" | "mask",
##                  "name": what it is}]}
## Each picture is read from the file, given its mip chain and compressed as the card holds it: colour and packed
## pictures to BC7, a normal map to BC5 (two channels), a one-channel mask to BC4; where the engine cannot make one
## of those here, the next of BC7, BC3/BC1 is tried and what was made is said. Each is saved as a
## PortableCompressedTexture2D (<out>/tex_<index>.res), which any Godot 4 loads straight onto the card, and
## <out>/result.json says for each: the file, its format, its size, its bytes on the card (all mips), and the time.
## Nothing is installed and nothing leaves the folder.

var inp: Dictionary = {}
var result: Dictionary = {"pictures": [], "errors": [], "notes": []}


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var path: String = ""
	for i in range(args.size()):
		if args[i] == "--input" and i + 1 < args.size():
			path = args[i + 1]
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if typeof(parsed) != TYPE_DICTIONARY:
		printerr("gate_pictures: cannot read %s" % path)
		quit(2)
		return
	inp = parsed
	_run.call_deferred()


func _fmt(f: int) -> String:
	var names: Dictionary = {Image.FORMAT_BPTC_RGBA: "BC7", Image.FORMAT_DXT1: "BC1", Image.FORMAT_DXT3: "BC2",
			Image.FORMAT_DXT5: "BC3", Image.FORMAT_RGTC_R: "BC4", Image.FORMAT_RGTC_RG: "BC5",
			Image.FORMAT_DXT5_RA_AS_RG: "BC3 (normal in two channels)", Image.FORMAT_RGBA8: "RGBA8 (not compressed)",
			Image.FORMAT_RGB8: "RGB8 (not compressed)", Image.FORMAT_R8: "R8 (not compressed)",
			Image.FORMAT_RG8: "RG8 (not compressed)", Image.FORMAT_L8: "L8 (not compressed)"}
	return String(names.get(f, "format %d" % f))


func _one(glb, spec: Dictionary, out_dir: String) -> Dictionary:
	var idx: int = int(spec["index"])
	var role: String = String(spec.get("role", "colour"))
	var row: Dictionary = {"index": idx, "name": String(spec.get("name", "")), "role": role}
	var t0: int = Time.get_ticks_msec()
	var img: Image = glb.image(idx)
	if img == null:
		row["error"] = "the picture could not be read from the file"
		return row
	row["size"] = [img.get_width(), img.get_height()]
	if img.is_compressed():
		img.decompress()
	var modes: Array = []
	var normal: bool = false
	if role == "mask":
		img.convert(Image.FORMAT_R8)
		modes = [PortableCompressedTexture2D.COMPRESSION_MODE_S3TC, PortableCompressedTexture2D.COMPRESSION_MODE_BPTC]
	elif role == "normal":
		img.convert(Image.FORMAT_RG8)       # two channels: the card's BC5; as three the engine makes BC1, too coarse
		normal = true
		modes = [PortableCompressedTexture2D.COMPRESSION_MODE_S3TC, PortableCompressedTexture2D.COMPRESSION_MODE_BPTC]
	else:
		img.convert(Image.FORMAT_RGBA8 if img.detect_alpha() != Image.ALPHA_NONE else Image.FORMAT_RGB8)
		modes = [PortableCompressedTexture2D.COMPRESSION_MODE_BPTC, PortableCompressedTexture2D.COMPRESSION_MODE_S3TC]
	img.generate_mipmaps(normal)
	var tex: PortableCompressedTexture2D = null
	for m in modes:
		var t: PortableCompressedTexture2D = PortableCompressedTexture2D.new()
		t.keep_compressed_buffer = true
		t.create_from_image(img, m, normal)
		if t.get_format() != Image.FORMAT_MAX and t.get_width() == img.get_width():
			var made: Image = t.get_image()
			if made != null and made.is_compressed():
				tex = t
				break
	if tex == null:
		row["error"] = "the engine made no compressed picture of it here"
		return row
	var data: Image = tex.get_image()
	var f: String = out_dir.path_join("tex_%d.res" % idx)
	var err: int = ResourceSaver.save(tex, f, ResourceSaver.FLAG_COMPRESS)
	if err != OK:
		row["error"] = "could not be saved (%d)" % err
		return row
	row["file"] = f.get_file()
	row["format"] = _fmt(data.get_format())
	row["gpu_bytes"] = data.get_data().size()
	row["mipmaps"] = data.has_mipmaps()
	row["file_bytes"] = FileAccess.get_file_as_bytes(f).size()
	row["ms"] = Time.get_ticks_msec() - t0
	# read back once: what a game will load must load
	var back: Resource = ResourceLoader.load(f, "", ResourceLoader.CACHE_MODE_IGNORE)
	row["loads"] = back is Texture2D and (back as Texture2D).get_width() == img.get_width()
	return row


func _run() -> void:
	var out_dir: String = String(inp["out"])
	DirAccess.make_dir_recursive_absolute(out_dir)
	var glb = load(String(inp["kit"]).path_join("polysmith_glb.gd")).new()
	if not glb.open_file(String(inp["glb"])):
		result["errors"].append("the file could not be read: " + String(inp["glb"]))
	else:
		for spec in inp.get("pictures", []):
			var row: Dictionary = _one(glb, spec, out_dir)
			result["pictures"].append(row)
			print("picture %s: %s" % [str(row.get("index")), JSON.stringify(row)])
			await process_frame
	result["engine"] = Engine.get_version_info().get("string", "")
	var fa: FileAccess = FileAccess.open(out_dir.path_join("result.json"), FileAccess.WRITE)
	fa.store_string(JSON.stringify(result, " "))
	fa.close()
	quit(0 if (result["errors"] as Array).is_empty() else 3)
