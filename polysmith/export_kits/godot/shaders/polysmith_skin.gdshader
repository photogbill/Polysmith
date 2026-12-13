// Polysmith's skin for the game engine (block E of build F; started from the two MIT skin shader sets in the ledger,
// written here). Every picture and number is named in the .glb's extras (`polysmith_skin`, docs/KIT.md); the kit's
// person script (polysmith_person.gd) fills them in. The plain-material preset (polysmith_person.gd, `plain = true`)
// gives lower tiers and other engines an ordinary PBR material instead.
//
//   colour      the made-up face, and the bare face beside it: `makeup` 1 is as the portrait, 0 the bare face
//   pigment     the colour moved in optical density along melanin and blood (the same split as skin.layers), so a
//               tone, a tan, a flush or pallor are numbers, and they read the same on every skin
//   relief      the head's normal map; the pores' tiling detail by region (strength and scale from pores_mask); six
//               wrinkle sets (two pictures of heights) each turned up by its shapes' weights (set every frame)
//   shading     subsurface scattering in skin mode, light through thin parts (ears, nostrils, lids), occlusion and
//               roughness (ORM), wet where a state wets it
//   states      flush, pallor, sweat, tears, grime, a bruise, sun: one number each over its own region mask
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx, sss_mode_skin;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap;
uniform sampler2D bare_tex : source_color, filter_linear_mipmap;
uniform bool has_bare = false;
uniform float makeup : hint_range(0.0, 1.0) = 1.0;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap;
uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap;      // r occlusion, g roughness
uniform bool has_orm = false;
uniform float roughness_base : hint_range(0.0, 1.0) = 0.55;
uniform sampler2D thin_tex : hint_default_black, filter_linear_mipmap;
uniform sampler2D pores_tile : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D pores_mask : hint_default_black, filter_linear;           // r strength, g scale (0.5..2)
uniform float pores_repeat = 50.0;        // how many tiles across the sheet's 0..1 (sheet width / tile width)
uniform float pores_strength : hint_range(0.0, 2.0) = 0.6;
uniform sampler2D wrinkles_a : hint_default_black, filter_linear_mipmap;    // brows up, brows down, squint
uniform sampler2D wrinkles_b : hint_default_black, filter_linear_mipmap;    // smile, nose, lips
uniform vec3 wrinkle_w_a = vec3(0.0);
uniform vec3 wrinkle_w_b = vec3(0.0);
uniform float wrinkle_strength = 4.0;
uniform sampler2D states_a : hint_default_black, filter_linear;            // flush, pallor, sweat, tears
uniform sampler2D states_b : hint_default_black, filter_linear;            // grime, bruise, sun
uniform float flush : hint_range(0.0, 1.0) = 0.0;
uniform float pallor : hint_range(0.0, 1.0) = 0.0;
uniform float sweat : hint_range(0.0, 1.0) = 0.0;
uniform float tears : hint_range(0.0, 1.0) = 0.0;
uniform float grime : hint_range(0.0, 1.0) = 0.0;
uniform float bruise : hint_range(0.0, 1.0) = 0.0;
uniform float sun : hint_range(0.0, 1.0) = 0.0;
uniform float melanin_shift = 0.0;
uniform float blood_shift = 0.0;
uniform float sss_strength : hint_range(0.0, 1.0) = 0.65;
uniform vec4 transmittance_color : source_color = vec4(0.9, 0.35, 0.22, 1.0);
uniform float transmittance_depth = 0.015;   // metres at full thinness (the file's own scale: the kit sets it)

const vec3 MELANIN = vec3(0.42, 0.57, 0.70);     // directions in optical density, skin.layers' own (MELANIN, BLOOD, SHADE)
const vec3 BLOOD = vec3(0.26, 0.86, 0.44);
const vec3 SHADE = vec3(0.57735, 0.57735, 0.57735);

vec3 to_srgb(vec3 c) { return pow(max(c, vec3(0.0)), vec3(1.0 / 2.2)); }
vec3 to_lin(vec3 c) { return pow(max(c, vec3(0.0)), vec3(2.2)); }

vec3 height_normal(sampler2D t, vec2 uv, vec3 w) {
	vec2 px = 1.0 / vec2(textureSize(t, 0));
	vec3 hx = texture(t, uv + vec2(px.x, 0.0)).rgb - texture(t, uv - vec2(px.x, 0.0)).rgb;
	vec3 hy = texture(t, uv + vec2(0.0, px.y)).rgb - texture(t, uv - vec2(0.0, px.y)).rgb;
	return vec3(-dot(hx, w), -dot(hy, w), 0.0);
}

void fragment() {
	vec3 base = texture(albedo_tex, UV).rgb;
	if (has_bare) {
		base = mix(texture(bare_tex, UV).rgb, base, makeup);
	}
	vec4 sa = texture(states_a, UV);
	vec4 sb = texture(states_b, UV);
	float d_blood = blood_shift + 0.25 * flush * sa.r - 0.6 * pallor * sa.g + 0.6 * bruise * sb.g + 0.15 * sun * sb.b;
	float d_mel = melanin_shift - 0.1 * pallor * sa.g + 0.3 * bruise * sb.g + 0.25 * sun * sb.b;
	float d_shade = 0.35 * grime * sb.r;
	vec3 od = -log(max(to_srgb(base), vec3(1.0 / 255.0)));
	od += d_mel * MELANIN + d_blood * BLOOD + d_shade * SHADE;
	ALBEDO = to_lin(exp(-od));
	// relief: the head's own normal map, the pores by region, the wrinkle sets by their shapes' weights
	vec3 n = texture(normal_tex, UV).rgb * 2.0 - 1.0;
	vec2 pm = texture(pores_mask, UV).rg;
	float scale = 0.5 + 1.5 * pm.g;
	vec3 pn = texture(pores_tile, UV * pores_repeat / max(scale, 0.25)).rgb * 2.0 - 1.0;
	vec3 wn = height_normal(wrinkles_a, UV, wrinkle_w_a) + height_normal(wrinkles_b, UV, wrinkle_w_b);
	n = normalize(vec3(n.xy + pn.xy * pm.r * pores_strength + wn.xy * wrinkle_strength, n.z));
	NORMAL_MAP = n * 0.5 + 0.5;
	float rough = roughness_base;
	float ao = 1.0;
	if (has_orm) {
		vec3 orm = texture(orm_tex, UV).rgb;
		ao = orm.r;
		rough = orm.g;
	}
	float wet = max(sweat * sa.b, tears * sa.a);
	rough = mix(rough, 0.12, wet * 0.85) + 0.15 * grime * sb.r;
	ROUGHNESS = clamp(rough, 0.05, 1.0);
	SPECULAR = 0.5 + 0.3 * wet;
	AO = ao;
	SSS_STRENGTH = sss_strength;
	// how much light passes follows the thin picture through the colour's strength; the depth stays the material's own.
	// (A depth of zero where the picture is 0 made the engine's transmittance divide by zero under any light without
	// shadows, and the whole skin drew black: build R, R2.1.)
	float thin = texture(thin_tex, UV).r;
	SSS_TRANSMITTANCE_COLOR = vec4(transmittance_color.rgb, transmittance_color.a * thin);
	SSS_TRANSMITTANCE_DEPTH = transmittance_depth;
	SSS_TRANSMITTANCE_BOOST = 0.0;
}
