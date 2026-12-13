// Polysmith's eye, the inner ball (block E of build F): the iris painted on the ball seen through the cornea's
// depth (a shift of the picture against the view, strongest at the iris's middle), the sclera matt and wet-edged by
// the cornea in front of it. The pupil's black takes no light (as the export's own occlusion and roughness say).
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx, cull_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap;
uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap;
uniform bool has_orm = false;
uniform float iris_depth = 0.035;          // the shift at the iris's middle, in the map's own units
uniform float limbal_dark = 0.25;

void fragment() {
	vec3 v = normalize(VIEW);
	vec3 nn = normalize(NORMAL);
	float facing = clamp(dot(nn, v), 0.0, 1.0);
	vec2 shift = (v.xy - nn.xy) * iris_depth * facing;
	vec4 c = texture(albedo_tex, UV + shift);
	float sclera = smoothstep(0.65, 0.85, max(c.r, max(c.g, c.b)));
	ALBEDO = c.rgb * mix(1.0 - limbal_dark * (1.0 - facing), 1.0, sclera);
	if (has_orm) {
		vec3 orm = texture(orm_tex, UV).rgb;
		AO = orm.r;
		ROUGHNESS = orm.g;
	} else {
		ROUGHNESS = 0.45;
	}
}
