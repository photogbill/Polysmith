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
//   shading     subsurface scattering in skin mode, occlusion and roughness (ORM), wet where a state wets it
//   light       the light function is written here (Burley diffuse, GGX highlight, as the engine's own) so that the
//   through     light through thin parts (ears, nostrils, lids) is computed here and not read from the shadow map:
//               from the thin picture (how many millimetres of skin the light crosses), the light's direction, and
//               whether the head itself stands between this point and the light (a sphere the kit places at the
//               skull). The engine's own transmittance reads thickness from the shadow map's depth, which draws
//               bands and red lines along a backlit ear's folds (build P, P0.2).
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
uniform vec4 transmittance_color : source_color = vec4(0.9, 0.35, 0.22, 0.6);     // a: how strong, over all
uniform float units_per_metre = 1.0;         // the file's own scale (a head at its template's scale is not in metres)
uniform float transmittance_depth = 0.004;   // how deep light reaches before it falls to 1/e, in the FILE's units:
//                                              the kit sets it (metres x units_per_metre) from the file's own scale
uniform float thin_near_mm = 3.0;            // the thin picture's 1.0: skin this thick or thinner (skin.relief)
uniform float thin_far_mm = 20.0;            // the thin picture's 0.0: this thick or thicker, nothing passes
uniform vec3 head_centre = vec3(0.0);        // the skull's middle in world space and its radius (the kit sets both,
uniform float head_radius = 0.0;             // each frame on a moving head); 0: no head known, nothing blocks

varying vec3 head_rel;                       // from the skull's middle to this point, in view space
varying float thin_v;                        // the thin picture here, for the light function
varying float f0_v;                          // the highlight's strength at normal incidence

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

void vertex() {
	head_rel = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz - (VIEW_MATRIX * vec4(head_centre, 1.0)).xyz;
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
	// light through thin parts is the light function's (below); the engine's own transmittance is left off: it
	// reads thickness from the shadow map (bands and lines on an ear), and with a depth of zero it divided by zero
	// under any light without shadows and drew the whole skin black (build R, R2.1).
	// the picture read twice: as it is, and wide (its sixth level, about 5 mm on a head's sheet), so a ragged spike
	// or a speck of "thin" in thick skin beside an ear or a lip passes nothing and a thin part's edge fades
	float thin_wide = textureLod(thin_tex, UV, 5.0).r;
	thin_v = min(texture(thin_tex, UV).r, smoothstep(0.2, 0.7, thin_wide));
	float spec = 0.5 + 0.3 * wet;
	f0_v = 0.16 * spec * spec;
}

void light() {
	float n_l = dot(NORMAL, LIGHT);
	float c_nl = max(n_l, 0.0);
	float c_nv = max(dot(NORMAL, VIEW), 1e-4);
	vec3 h = normalize(VIEW + LIGHT);
	float c_nh = max(dot(NORMAL, h), 0.0);
	float c_lh = max(dot(LIGHT, h), 0.0);
	// diffuse: Burley, as the engine's diffuse_burley
	float fd90 = 0.5 + 2.0 * c_lh * c_lh * ROUGHNESS;
	float fd_v = 1.0 + (fd90 - 1.0) * pow(1.0 - c_nv, 5.0);
	float fd_l = 1.0 + (fd90 - 1.0) * pow(1.0 - c_nl, 5.0);
	DIFFUSE_LIGHT += LIGHT_COLOR * ATTENUATION * (fd_v * fd_l * c_nl / PI);
	// highlight: GGX with Smith's correlated visibility and Schlick's Fresnel, as the engine's specular_schlick_ggx
	float a = ROUGHNESS * ROUGHNESS;
	float a2 = a * a;
	float dd = c_nh * c_nh * (a2 - 1.0) + 1.0;
	float d_ggx = a2 / (PI * dd * dd);
	float vis = 0.5 / max(c_nl * sqrt(c_nv * c_nv * (1.0 - a2) + a2) + c_nv * sqrt(c_nl * c_nl * (1.0 - a2) + a2), 1e-4);
	float fres = f0_v + (1.0 - f0_v) * pow(1.0 - c_lh, 5.0);
	SPECULAR_LIGHT += LIGHT_COLOR * ATTENUATION * SPECULAR_AMOUNT * (d_ggx * vis * fres * c_nl);
	// light through: only where the picture says the skin is thin
	if (thin_v > 0.004 && transmittance_color.a > 0.0) {
		float thick = mix(thin_far_mm, thin_near_mm, thin_v) * 0.001 * units_per_metre;      // in the file's units
		float pass = exp(-thick / max(transmittance_depth, 1e-6)) * smoothstep(0.0, 0.08, thin_v);
		// the far side's light, wrapped a little round the edge so the lit side meets it without a line
		float back = clamp(-n_l * 0.75 + 0.25, 0.0, 1.0);
		// is the head between this point and the light? (a smooth test against the skull's sphere, no shadow map)
		float clear = 1.0;
		if (head_radius > 0.0) {
			float along = dot(-head_rel, LIGHT);                     // how far toward the light the skull's middle lies
			float miss = length(-head_rel - along * LIGHT);          // how near the ray to the light passes it
			float blocked = (1.0 - smoothstep(0.85 * head_radius, 1.10 * head_radius, miss))
					* smoothstep(0.0, 0.3 * head_radius, along);
			clear = 1.0 - blocked;
		}
		// a directional light's attenuation is only its shadow: left out. A lamp's falls off with distance too and
		// the two cannot be told apart here, so a lamp keeps it.
		float reach = LIGHT_IS_DIRECTIONAL ? 1.0 : ATTENUATION;
		DIFFUSE_LIGHT += LIGHT_COLOR * transmittance_color.rgb * (transmittance_color.a * pass * back * clear * reach / PI);
	}
}
