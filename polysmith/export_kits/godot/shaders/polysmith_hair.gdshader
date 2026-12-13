// Polysmith's hair (block E of build F): strips and shell. Anisotropic highlight along the hair's own direction (the
// tangents the hair lane writes run along each strip and along the shell's flow), alpha hash for the cut-out (no
// sorting, steady under temporal anti-aliasing), the vertex colour's alpha fading the cap at the hairline, a darker
// root (the strip's own root to tip, from its UV's v, as the atlas lays tiles root at the top).
shader_type spatial;
render_mode cull_disabled, depth_draw_opaque, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap;
uniform bool has_normal = false;
uniform float anisotropy : hint_range(-1.0, 1.0) = 0.55;
uniform float roughness : hint_range(0.0, 1.0) = 0.55;
uniform float hash_scale = 1.0;
uniform float root_dark : hint_range(0.0, 1.0) = 0.3;
uniform bool cut_out = true;
uniform vec2 tile_size = vec2(128.0, 512.0);     // a tile's size in the atlas (the hair lane's), for root to tip

void fragment() {
	vec4 c = texture(albedo_tex, UV);
	vec2 atlas = vec2(textureSize(albedo_tex, 0));
	float along = fract(UV.y * atlas.y / tile_size.y);       // 0 at a tile's root, 1 at its tip
	ALBEDO = c.rgb * COLOR.rgb * mix(1.0 - root_dark, 1.0, smoothstep(0.0, 0.35, along));
	if (cut_out) {
		ALPHA = c.a * COLOR.a;
		ALPHA_HASH_SCALE = hash_scale;
	}
	if (has_normal) {
		NORMAL_MAP = texture(normal_tex, UV).rgb;
	}
	ROUGHNESS = roughness;
	ANISOTROPY = anisotropy;
	ANISOTROPY_FLOW = vec2(0.0, 1.0);
}
