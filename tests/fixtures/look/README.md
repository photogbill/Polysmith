# Known-bad and known-good stills (build R, R0)

Crops of the engine's stills from the first full finish test (build F's run of 2026-12-12), kept as the faults each
new number must fail by name, and of the engine kit's own stills as the pictures every number must pass. Each is cropped
so no fixture shows a whole portrait, and none names a subject. `scale` is the fixture's pixels per pixel of its still.

| Fixture | What it holds | Must fail | Lane | Still, scale |
|---|---|---|---|---|
| `skin_black_cheek.png` | the layered skin pack drawn black: a cheek close-up 89% black | R0.2 black still | skin | Skin set, cheek_close, 0.48 |
| `skin_black_front.png` | the same pack's front still, the face black under the eyes | R0.2 black still | skin | Skin set, front, 0.94 |
| `skin_black_neck.png` | the same pack's neck close-up, black | R0.2 black still | skin | Skin set, neck_close, 0.56 |
| `head_clipped_front.png` | the head set's front still: forehead, cheeks and neck clipped to white | R0.2 clipped white | head | Head set, front, 1.0 |
| `head_temple_patch.png` | hard-edged pale patches at the temple and behind the ear | R0.6 on the sheet (`head_sheet_temple_seam.png`); the still shows it | head | Head set, three_quarter_left, 1.0 |
| `head_patch_behind_ear.png` | the same patches and the dark patch behind the ear, from the side | R0.6 on the sheet; the still shows it | head | Head set, profile, 0.79 |
| `hands_white_palm.png` | white unpainted patches over the palm and fingers | R0.2 clipped white; R0.6 on the sheet (`hands_sheet_unpainted.png`) | hands | Hands set, spread_left_palm, 0.64 |
| `hands_white_back.png` | white fingers on the back of the other hand | R0.2 clipped white; R0.6 on the sheet (`hands_sheet_unpainted.png`) | hands | Hands set, spread_right_back, 0.64 |
| `perform_aa_jaw_teeth.png` | an open vowel: the jaw pulled to one side, the teeth two points | performance jaw and teeth | performance | Performance set, mark_viseme_aa, 1.0 |
| `perform_oh_jaw_teeth.png` | a rounded vowel: the same | performance jaw and teeth | performance | Performance set, mark_viseme_oh, 1.0 |
| `skin_black_probe_soft.png` | build R, R2.1: the layered pack drawn under a preset with shadowless lights (fill, rim), the cheek black: the kit's skin shader gave the engine a transmittance depth of zero | R0.2 black still | skin | Skin set probe, cheek, 1.0 (crop) |
| `good_skin_cheek_kit.png` | build R, R2.1: the same kind of pack after the fix, the cheek under the kit's light | nothing (passes R0.2) | skin | Skin set, cheek_close, 1.0 (crop) |
| `skin_ear_red_line.png` | the ear lit from behind: a hard red line, not light through the ear | R2.4 (skin) | skin | Skin set, ear_backlit, 0.74 |
| `skin_hand_face_tone.png` | the chin beside the hand under the same light: two tones | face to hands tone | skin, person | Skin set, hand_beside_face, 0.53 |
| `head_eye_ring.png` | a thick black ring round the eye; the iris grey | R0.4 eye band, R0.5 | head | Head set, eyes_close, 1.0 |
| `head_nostrils_lip.png` | glossy nostrils; a torn lip corner | R1.5 | head | Head set, mouth_close, 0.63 |
| `body_yoke_cape.png` | the yoke as a stiff shiny cape with a ragged collar | R0.8 overhang | body | Body set, shoulders_close_three_quarter, 0.5 |
| `body_chest_torn.png` | torn, crumpled surface at the chest and armpits | R0.8 open boundary | body | Body set, chest_close_front, 0.5 |
| `hair_comb_hairline.png` | the hairline as a comb of even teeth; the crown's cracked seam | R0.7 hairline evenness | hair | Hair set (first subject), hairline_close, 0.42 |
| `hair_crown_seam.png` | a smooth helmet with a cracked seam along the crown | R0.7 crown step | hair | Hair set (first subject), crown_close, 0.56 |
| `hair_chalk_head.png` | hair judged on a chalk-white head | R0.7 chalk head; R0.2 clipped white | hair | Hair set (braided subject), front, 1.0 |
| `hair_wavy_black_mass.png` | a glossy crumpled black mass on one side | R0.7 shell share | hair | Hair set (wavy subject), front, 0.79 |
| `hair_curl_panels.png` | flat panels standing off the head like a brim | R0.7 flat panels | hair | Hair set (curl subject), front, 0.83 |
| `head_sheet_temple_seam.png` | the head's sheet at the temple and ear: the portrait's skin ends in a hard ragged line on the flat base (the pale patches) | R0.6 hard edge (73 mm) | head | the Head part's sheet, measured at 2048 wide, 0.188 mm a texel |
| `head_sheet_neck_seam.png` | the head's sheet down the neck: the seam | R0.6 hard edge (162 mm) | head | the same sheet, 0.166 mm a texel |
| `hands_sheet_unpainted.png` | the hands' sheet: 34% of the hands' footprint left the bake's white | R0.6 unpainted | hands | the Hands part's sheet, 0.729 mm a texel |
| `good_head_sheet_forehead.png` | known-good: the same head sheet's forehead, inside the portrait | passes R0.6 | head | 0.207 mm a texel |
| `good_head_sheet_cheek.png` | known-good: the same sheet's cheek | passes R0.6 | head | 0.204 mm a texel |
| `good_perform_th_level.png` | the same run's TH mark: the opening level (a wedge of 6 degrees); the best the run has, not a perfect mouth | passes the jaw measure | performance | Performance set, mark_viseme_TH, 1.0 |
| `good_kit_lower_face.png` | known-good: the kit's own front still, the same crop as `head_clipped_front.png` | passes R0.2 | kit | kit test, kit_front, 1.0 |
| `good_kit_cheek.png` | known-good: the kit's cheek close-up | passes R0.2 | kit | kit test, kit_cheek_close, 0.51 |

Other lanes add their own fixtures here (the head lane's `head_*_bad.png` and `head_*_good.png`), each with its line.
The faces' proportions (the long, gaunt face) are judged against the portrait (R0.4), not from a crop.

Each `*_sheet_*.png` has a `*_footprint.png` beside it: the part's own footprint on that crop (white where the part's
triangles lie, a texel in from their edge). R0.6 is judged on sheets, where a colour step is the picture's own and not
the light's: on a still, shading (an ear's fold, a nostril, the outline) steps as hard as a seam does.

## Build P, block P0: the measures the lanes found missing

Each is the fault its measure must fail by name; the tests are in `tests\test_buildp_ground.py`. Arrays and points
hold no picture; none names a subject.

| Fixture | What it holds | Must fail | Lane |
|---|---|---|---|
| `face_lit_and_flat_points.json` | a face finder's 478 points on a portrait, on an engine's lit front still and on the same view with no light, each laid on one frame by its eye corners | the lit still fails the outline (88%), the unlit one does not (92%): `look.face` judges the shape on the unlit still | head, skin, person |
| `body_collar_shelf.npz` | a joined figure's body from 1.24 to 1.48 m up with its collar piece and the head's neck: the collar whose rim passes R0.8 and which reads as a shelf | `look.collar`: bulge (median 32 mm outside the line from neck to rim) and thickness (26 mm over what lies under it) | body |
| `hands_sheet_near_white.png` (and `_footprint.png`) | the hands' sheet after a tone move and a resample: its white is (246, 241, 238), which the exact fill count passes at 0% | `texels.unpainted` near white (20%) | hands, skin |
| `light_key_clips_skin.png` | the card still under the studio light as first built: the grey card at 190 and the skin patch that faces the key at (255, 247, 225) | `picture.card` key patch: the preset's key is too strong for skin | every set |
| `good_light_key_patch.png` | the same still under the shared `neutral_studio`: the card at 122, the key patch (224, 184, 157) | nothing: it must pass | every set |
| `teeth_no_row_open_mouth.npz` | a fitted head's mouth only (the inner lip line, the teeth, the lips' skin within 45 mm) and five mouth shapes' movements: an open mouth that draws no upper teeth, and a vowel that shows two tips | `look.teeth`: no upper teeth show (jaw open, viseme aa); not a row (viseme oh) | head, performance |
| `body_dark_clothes_lit.png`, `body_dark_clothes_own_colour.png` | a figure's chest in black leather from the Body set, lit, and the same view drawn without light (each surface in its own colour) | R0.2's black: the lit still fails the old way (8% black), passes when black is judged only where the surface's own colour is not black | body, hands |
| `hands_lit/point_left_palm.png`, `hands_lit/own_colour/point_left_palm.png` | a painted hand's palm view from the Hands set, lit, and the same view drawn without light | R0.6's near white: the lit still failed the old way (6% of the palm, the key light's sheen on pale skin), passes when near white counts only where the hand's own colour is near white too; a grey-white patch painted into both still fails | body, hands |

The card stills' boxes, in the fixtures' own pixels: the card [29, 275, 439, 685], the skin patch [583, 357, 829, 603],
the patch facing the key [455, 65, 505, 115].

