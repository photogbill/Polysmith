// Polysmith's cornea (block E of build F): the clear front of the eye, refracting what is behind it (the iris) a
// little, with a sharp wet highlight and a fresnel edge.
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
// how far what lies behind is shifted, as a length at the eye (the file's own units; the person script sets it from
// the eyeball's size, about a sixth of its width). It was a share of the screen (0.015): right in a close-up, but from
// a gameplay distance the eye is a few pixels wide and the shift read the lids and the cheek instead of the iris, so
// the eyes stood as pale blanks.
uniform float refraction_m = 0.004;
uniform float edge = 0.35;

void fragment() {
	float fres = pow(1.0 - clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0), 4.0);
	vec4 here = PROJECTION_MATRIX * vec4(VERTEX, 1.0);
	vec4 there = PROJECTION_MATRIX * vec4(VERTEX + vec3(refraction_m, refraction_m, 0.0), 1.0);
	vec2 off = NORMAL.xy * abs(there.xy / there.w - here.xy / here.w) * 0.5;
	ALBEDO = texture(screen_tex, SCREEN_UV - off).rgb;
	ALPHA = clamp(0.92 + fres * edge, 0.0, 1.0);
	ROUGHNESS = 0.02;
	SPECULAR = 0.9;
	METALLIC = 0.0;
}
