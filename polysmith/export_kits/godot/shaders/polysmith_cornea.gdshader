// Polysmith's cornea (block E of build F): the clear front of the eye, refracting what is behind it (the iris) a
// little, with a sharp wet highlight and a fresnel edge.
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float refraction = 0.015;
uniform float edge = 0.35;

void fragment() {
	float fres = pow(1.0 - clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0), 4.0);
	vec2 off = NORMAL.xy * refraction;
	ALBEDO = texture(screen_tex, SCREEN_UV - off).rgb;
	ALPHA = clamp(0.92 + fres * edge, 0.0, 1.0);
	ROUGHNESS = 0.02;
	SPECULAR = 0.9;
	METALLIC = 0.0;
}
