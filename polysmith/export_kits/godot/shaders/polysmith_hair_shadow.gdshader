// Polysmith's hair, its shadow only (build P, P0.3). A hashed cut-out casts a dithered shadow: flecks on the head
// under the strips. So the strips cast none themselves; a twin of the same mesh, drawn into the shadow passes only,
// casts it through a hard cut-out that keeps each strip's solid core, and the light's own blur softens it. The person
// script (polysmith_person.gd) makes the twin; the Hair set judges hair with the very same twin and cut.
shader_type spatial;
render_mode cull_disabled, unshaded;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap;
uniform float cut : hint_range(0.0, 1.0) = 0.9;

void fragment() {
	ALBEDO = vec3(0.0);
	ALPHA = texture(albedo_tex, UV).a * COLOR.a;
	ALPHA_SCISSOR_THRESHOLD = cut;
}
