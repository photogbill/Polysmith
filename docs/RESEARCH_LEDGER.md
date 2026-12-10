# Polysmith research ledger

*Compiled 2026-12-10. This is the evidence behind `BUILD_PLAN.md`: every tool, model, template and paper
looked at, what its licence said, where that was read, and the verdict. Phase 0 turns the tables here into
`polysmith\licences.json`.*

**How to read the verdicts**

- **use**: stated licence allows commercial use; read at the source named.
- **use, with conditions**: allowed, with something to carry (a credit, the licence text, a place it may
  not be used).
- **owner's call**: signals conflict or the question is about training data; the owner of the games has
  ruled to go by the stated licence.
- **reference only**: the idea may be used, the code or weights may not (no licence, or research-only).
- **no**: stated licence forbids what a commercial game needs.
- **unread**: nobody has opened the licence yet. Blocks export until read.

"Read at" is a page that was opened on 2026-12-10 unless a date is given. Several pages were read from a
stored copy weeks old (noted as *stored copy*); a source can change, so Phase 0 reads each one again and
saves the licence text.

**Written here.** Where a verdict says *written here*, Polysmith writes the method itself from the paper.
A licence covers code, not a method, so this is allowed when no code is copied. A patent is different: it
follows the method. Any method from a company's lab gets a **patent look** recorded before it is built
(what was searched, when, what turned up). A patent look is a record of a search and nothing more.

Nothing here is legal advice. It is a record of what each source says about itself.

---

## 1. Generation

| Tool | Role | Licence as read | Read at | Verdict |
|---|---|---|---|---|
| TRELLIS.2 (Microsoft), model and code | picture to 3D | MIT | huggingface.co/microsoft/TRELLIS.2-4B · github.com/microsoft/TRELLIS.2 | **use**, through ComfyUI's own nodes only |
| TRELLIS.2 reference pipeline's nvdiffrast and nvdiffrec | rasterising, materials | NVIDIA Source Code License: research and evaluation only | blog.comfy.org/p/trellis2-and-pixal3d-are-now-native | **no**. This is why the reference pipeline is not used. |
| ComfyUI native TRELLIS.2 and Pixal3D nodes (0.34.0 and later) | the route used | a from-scratch rewrite with neither NVIDIA library | blog.comfy.org (same page) · comfy.org/pixal3d-trellis2.md | **use** |
| Pixal3D (Tencent ARC), code and weights | picture to 3D, buildings; has a multi-view variant | MIT now (GitHub README; Hugging Face lists MIT). At release in June 2026 it was academic-only and excluded the EU. | github.com/TencentARC/Pixal3D *(stored copy 2026-11-11)* · huggingface.co/TencentARC/Pixal3D | **use**; save the licence text with the date |
| DINOv3 (Meta) | Pixal3D's picture encoder | DINOv3 License: commercial use allowed, the licence travels with any copy, no military use | ai.meta.com/resources/models-and-libraries/dinov3-license | **use, with conditions** |
| Hunyuan3D 2.x (Tencent) | picture to 3D | community licence that does not apply in the EU, the UK or South Korea | the licence text as mirrored; huggingface.co/tencent/Hunyuan3D-2 | **no** for a game sold worldwide |
| AniGen (VAST) | picture to a rigged model in one pass | MIT (weights page); built on the first TRELLIS | huggingface.co/VAST-AI/AniGen | **use**; research track |
| FLUX.2 [klein] 4B | pictures, and the "strands made clear" edit in the hair lab | Apache-2.0 per RPG_Forge's own record (`docs/EDITING_MODELS.md`, read 2026-11-17) | the forge's record | **use** |

## 1a. ComfyUI as the engine anyone can plug in

What Polysmith relies on, as read on 2026-12-10 at docs.comfy.org unless another page is named.

| Fact | Detail | Read at |
|---|---|---|
| The interface | `/system_stats` (Python, devices, graphics memory), `/object_info` (every node type and what it takes), `/models/<folder>`, `/upload/image`, `/prompt` (POST queues a workflow, GET gives the queue), `/history/<id>`, `/view`, and `/ws` for live progress | development/comfyui-server/comms_routes |
| Default addresses | `127.0.0.1`, port `8188` for portable and manual installs; the Desktop app uses `8000`; `--listen` and `--port` change them | development/comfyui-server/startup-flags · installation/desktop/usage/migrate |
| Workflow format | a workflow must be exported in API format (Workflow → Export (API)) to be sent to `/prompt` | several integration guides |
| Comfy Cloud | `https://cloud.comfy.org`, every request carries `X-API-Key`, routes under `/api`, described as compatible with the local interface; needs a subscription; marked experimental; uploads ignore subfolders | development/cloud/overview · development/cloud/api-reference |
| Built-in image-to-3D | TRELLIS.2 and Pixal3D are core nodes from ComfyUI 0.34.0, with mesh clean-up, texture baking and .glb export, and without the two non-commercial NVIDIA libraries | blog.comfy.org/p/trellis2-and-pixal3d-are-now-native · instasd.com guide |
| The template | `3d_pixal3d_trellis2_image_to_model` in Comfy-Org's workflow templates (MIT per the forge's record) | docs.comfy.org/tutorials/3d/trellis2 |

Model files the shipped generation workflow needs, and where each goes:

| File | Folder under `ComfyUI/models/` | Published at |
|---|---|---|
| `trellis_2_int8_convrot.safetensors` | `diffusion_models/` | huggingface.co/Comfy-Org/TRELLIS.2 (listed MIT) |
| `pixal3d_int8_convrot.safetensors` | `diffusion_models/` | huggingface.co/Comfy-Org/Pixal3D |
| `trellis_2_shape_vae_bf16.safetensors` | `vae/` | huggingface.co/Comfy-Org/TRELLIS.2 |
| `trellis_2_texture_vae_bf16.safetensors` | `vae/` | huggingface.co/Comfy-Org/TRELLIS.2 |
| `birefnet.safetensors` (background removal; TRELLIS.2 side only) | `background_removal/` | huggingface.co/Comfy-Org/BiRefNet |
| `dino_v3_L_naf_fp32.safetensors` (DINOv3 ViT-L + the NAF upsampler; **both** models) | `clip_vision/` | huggingface.co/Comfy-Org/Pixal3D *(added 2026-12-10, Phase 0: read from the template's own loader nodes)* |
| `moge_2_vitl_normal_fp16.safetensors` (MoGe-2, field of view; Pixal3D side only) | `geometry_estimation/` | huggingface.co/Comfy-Org/MoGe *(added 2026-12-10, Phase 0)* |

*Phase 0, 2026-12-10:* the template's loader nodes publish the two VAE files at huggingface.co/Comfy-Org/Pixal3D (they are
also listed on Comfy-Org/TRELLIS.2). Polysmith now reads this list from the template itself, so it follows the template.

Ledger notes for this part:

- **ComfyUI itself:** a program that is run, like Blender. GPL-3.0, read at github.com/Comfy-Org/ComfyUI on
  2026-12-10 (Phase 0); the text is saved in `docs/licences/comfyui__LICENSE`.
- **DINOv3 in TRELLIS.2 too** *(2026-12-10)*: in the shipped workflow both models read the picture through the same
  DINOv3+NAF file, so DINOv3's conditions (its licence travels with a copy; no military use) apply to TRELLIS.2 models as
  well. **NAF** (valeo.ai, the upsampler merged into that file) is Apache-2.0, read at github.com/valeoai/NAF.
- **MoGe-2** *(2026-12-10)*: Pixal3D's side needs it; MIT, read at github.com/microsoft/MoGe and
  huggingface.co/Ruicheng/moge-2-vitl-normal.
- **BiRefNet:** described as MIT on a third-party model card, which also notes its general weights were
  trained on a dataset released for non-commercial use. By the owner's rule this goes by the stated
  licence; the note is kept.
- **Community TRELLIS.2 node packs** (for example the one whose install steps fetch `nvdiffrast` and
  `nvdiffrec` wheels): these still use the two NVIDIA libraries. A workflow built on them is **no** for
  commercial work, and Polysmith should say so when it sees their nodes in a brought workflow.
- **Smaller cards:** only 1024 on a 16 GB card is proven (the forge's record). Quantised community models
  exist for 8 GB cards but come through node packs that must be read first.

## 2. Heads, faces and bodies as templates

| Tool | Role | Licence as read | Read at | Verdict |
|---|---|---|---|---|
| MakeHuman assets | template head, hands, body, eyes, teeth, hair | core assets CC0 | static.makehumancommunity.org/about/license.html | **use** |
| MPFB2 (Blender add-on) | brings MakeHuman into Blender | GPL-3.0 code; assets CC0 | same page · extensions.blender.org/add-ons/mpfb | **use** (installed: 2.0.18) |
| MakeHuman "Faceunits 01" | 54 ARKit-style face shapes | CC0 (functional asset packs) | static.makehumancommunity.org/assets/assetpacks/index.html | **use**; not installed yet |
| MakeHuman "Visemes 01 / 02" | Microsoft-style and Meta-style visemes | CC0 | same page | **use**; not installed yet |
| MakeHuman hair editor pack, "Hair 01" | curve hair, ready styles | CC0 (functional packs); individual third-party packs vary (some CC-BY) | same page | **use**; check each pack |
| ICT-FaceKit light (USC ICT) | template head: 26,719 vertices in all, 53 ARKit-named shapes, eyes with lashes, 32 separate teeth, gums, tongue, 100 identity shapes | MIT | github.com/USC-ICT/ICT-FaceKit *(stored copy 2026-10-27)* | **use** |
| ICT Face Model full | more shapes, a face rig | separate USC licence, by contact | same page | **no** (not needed) |
| GNM Head (Google) | parametric head with eyeballs, teeth, tongue; 383 expression components (not ARKit-named); examples export OBJ; no Blender route documented | Apache-2.0 | github.com/google/GNM *(stored copy 2026-10-15)* | **use**; research track |
| Momentum Human Rig, MHR (Meta) | full body with hands and 72 face shapes, 7 levels of detail | Apache-2.0 | github.com/facebookresearch/MHR | **use**; alternative template |
| Anny (NAVER) | body from MakeHuman, with separate hand and face models | Apache-2.0 | arxiv.org/abs/2511.03589 · pypi.org/project/anny | **use**; alternative template |
| SAM 3D Body (Meta) | a body and hands from one picture, into MHR | SAM License: commercial allowed; licence travels; no military, weapons or ITAR-controlled use | github.com/facebookresearch/sam-3d-body · roboflow.com/model-licenses/segment-anything-3 | **use, with conditions** |
| FLAME 2023 Open | head model | CC-BY-4.0 (released November 2025) | flame.is.tue.mpg.de | **use, with conditions** (credit). Only this version. |
| FLAME 2017, 2019, 2020, 2023 (not Open) | head model | research-only | flame.is.tue.mpg.de/modellicense.html | **no** |
| SMPL, SMPL-X, MANO | body, hands | research-only without a paid licence | widely documented | **no**. Check every paper's method section for them. |

## 3. Fitting a template to a likeness

| Tool | Role | Licence as read | Read at | Verdict |
|---|---|---|---|---|
| Template wrap (landmarks, warp, non-rigid fit) | Polysmith's `head.fit` | written here | — | **ours** |
| MediaPipe Face Landmarker (Google) | 478 landmarks and 52 shape scores from a picture | Apache-2.0, code and models, per repackagers; Google's own model cards are the source to save | developers.google.com/edge/mediapipe/solutions/vision/face_landmarker | **use**; save the model card |
| HeadWrap (Blender add-on, paid) | fits a template head to a generated head, adds eyes, teeth, tongue | GPL-3.0-or-later code; template from MakeHuman (CC0); landmark models Apache-2.0 | superhivemarket.com/products/headwrap | **reference** (GPL: may be read and reused in a GPL program) |
| RealFace Rig (paid) | bakes the 52 ARKit shapes on a realistic head | GPL-3.0-or-later | superhivemarket.com/products/realface-rig | **reference** |
| B-Skin, WrapZar, BWrap, Wrap for Blender (paid) | base-mesh wrapping and texture transfer | GPL (as listed) | superhivemarket.com | **reference** |
| OmniFaceRig (paper) | face rig with mouth interior for any character | no code, no licence; a benchmark dataset only | arxiv.org/abs/2606.08043 · omnifacerig.github.io | **reference only** |
| RigAnyFace (paper) | learned face shapes for any mesh, with separate eyeballs | no code published | wenchao-m.github.io/RigAnyFace.github.io | **reference only**; method noted in section 9 |
| Blendshape generation for disconnected parts (paper) | ARKit shapes for anime-style models | paper only (paper under CC BY-NC-SA) | arxiv.org/abs/2610.35076 | **reference only** |

## 4. Skeletons and skin weights

| Tool | Role | Licence as read | Read at | Verdict |
|---|---|---|---|---|
| Make-It-Animatable | the current rigger for people (Mixamo-named skeleton, finger bones) | code MIT; weights page Apache-2.0 and names a Mixamo dataset; one hosted demo copy tagged CC-BY-NC | github.com/jasongzy/Make-It-Animatable · huggingface.co/jasongzy/Make-It-Animatable | **owner's call: use**, by the stated licence |
| UniRig (VAST) | skeleton and weights for anything | MIT code and weights; training data CC-BY-4.0 (per a repackager) | github.com/VAST-AI-Research/UniRig · huggingface.co/VAST-AI/UniRig | **use** |
| SkinTokens (VAST) | UniRig's successor | MIT (model card) | huggingface.co/VAST-AI/SkinTokens | **use**; test |
| Puppeteer (ByteDance Seed) | skeleton, weights, video-guided animation | Apache-2.0 (source headers) | github.com/Seed3D/Puppeteer | **use**; test |
| ComfyUI-UniRig node pack | the nodes round both riggers | GPL-3.0, a tool that is run, per the forge's record | the forge's record | **use** |
| RigAnything (UCSD, Adobe Research, Hillbot) | template-free rigging in any pose | Adobe Research License: non-commercial research and teaching only | github.com/Isabella98Liu/RigAnything/blob/main/LICENSE.md *(stored copy 2026-09-17)* | **no** |
| PIS, Pose-Interpolation Smoothness (paper) | smooths noisy skin weights, no training | code now MIT (the repository has a LICENSE file, read 2026-12-10) | arxiv.org/abs/2612.10443 · github.com/Fugtemypt123/PIS | **use** (the code may be read and reused); `body.weights` is still written from the paper. *Changed 2026-12-10: was "no licence stated".* |
| Quaternius Universal Animation Library | the motions | CC0 per the forge's record | the forge's record | **use** |
| Mixamo test dances shipped with the rigging pack | testing the pack | Adobe terms: test only | the forge's record | **no**, never shipped |

## 5. Meshes: retopology, UVs, levels of detail, collision

| Tool | Role | Licence as read | Read at | Verdict |
|---|---|---|---|---|
| QuadWild with Bi-MDF | quad remeshing | GPL-3.0 | github.com/cgg-bern/quadwild-bimdf | **use** |
| QRemeshify | Blender add-on on QuadWild Bi-MDF, free | GPL | 80.lv article · superhivemarket.com/products/qremeshify | **use** |
| QuadLoom (the Rust add-on) | feature-aligned quad remesh; carries UVs, materials, vertex groups; **does not carry shape keys**; Windows x64; version 0.4.0 beta | GPL-3.0-or-later | github.com/CloudyTabzy/QuadLoom *(stored copy 2026-10-26)* | **use**; a swappable stage |
| QuadLoom (the paper, arXiv 2612.09587) | an agent that sketches edge loops from renders | page could not be read (fetch limit, again twice on 2026-12-10) | — | **unread**; appears to be a different project from the add-on; no phase uses it |
| xatlas | UV atlas | MIT | github.com/jpcy/xatlas | **use**; makes many small charts on generated props |
| meshoptimizer, gltfpack | simplification, glTF packing | MIT | github.com/zeux/meshoptimizer | **use** |
| CoACD | convex hulls for collision | MIT | github.com/SarahWeiii/CoACD | **use** |
| Blender add-ons already installed (CurioMesh, LODGen, Relief Rebake, bakers, 3D Print Toolbox, Mio3 UV, UniV and others) | retopology, baking, checks, UV | GPL, from extensions.blender.org | the forge's `docs/BLENDER_ADDONS.md` | **use** |
| Kiln, Q-MAGIC, QuadGPT (papers) | mesh repair, quad generation | no code found; Kiln's paper is CC BY-NC-ND | arxiv.org/abs/2611.37349 · 2610.19777 · 2509.21420 | **reference only** |
| TaoTex, "Let It Glow" (papers) | texture sharpening, emission maps | no code found | arxiv.org/abs/2609.34934 · 2611.37798 | **reference only** |
| PartField (NVIDIA) | learned part segmentation | NVIDIA License, 3.3: non-commercial research and educational use only | github.com/nv-tlabs/PartField (LICENSE), 2026-12-10 | **no** |
| P3-SAM (Tencent Hunyuan3D-Part) | learned part segmentation | Tencent Hunyuan 3D-Part Community Licence: not in the EU, the UK or South Korea | github.com/Tencent-Hunyuan/Hunyuan3D-Part (LICENSE), 2026-12-10 | **no** for a game sold worldwide |
| HoloPart (VAST) | part completion | MIT | github.com/VAST-AI-Research/HoloPart (LICENSE), 2026-12-10 | **use**; research track |
| OmniPart (HKU MMLab) | part-aware generation | MIT | github.com/HKU-MMLab/OmniPart (LICENSE), 2026-12-10 | **use**; research track |

## 6. Hair

### 6.1 What was found

| Tool | Role | Licence as read | Read at | Verdict |
|---|---|---|---|---|
| DiffLocks (MPI, Meshcapade) | picture to strands | non-commercial research, education and art; commercial through Meshcapade | difflocks.is.tue.mpg.de/license.html | **no** |
| HairStep | picture to strands | code MIT (repository LICENSE); dataset and checkpoints non-commercial research only (README) | github.com/starVisionTeam/HairStep, 2026-12-10 | **no** (the checkpoints) |
| Perm (Yale, Adobe Research) | parametric hair | **MIT** (repository LICENSE, covering the code and the released checkpoints); models trained on Adobe's internal data and the single-view pipeline only by an individual release licence. Its released checkpoints were trained on USC-HairSalon and Hair20k (both non-commercial, below) | github.com/c-he/perm (LICENSE, README), 2026-12-10 | **use, by the stated licence** (owner's rule); research track. *Changed 2026-12-10: was unread, "expect research-only".* |
| Hair20k | strand dataset | terms of use: "internal, non-commercial research, evaluation or testing purposes only"; no sublicensing or distribution | zhouyisjtu.github.io/project_hair/hair20k.html, 2026-12-10 | **no** |
| USC-HairSalon | strand dataset | terms of non-commercial use, same wording | huliwenkidkid.github.io/liwenhu.github.io, 2026-12-10 | **no** |
| HairLRM (SIGGRAPH 2026) | strands from an image-to-3D mesh, trained | no code found | arxiv.org/abs/2606.15238 | **reference only** |
| **Strand-based Hairstyle Generation via Large Reconstruction and Multimodal Models** (LIGHTSPEED, August 2026) | strands from an image-to-3D mesh, a multimodal model and classical geometry, **no training** | paper only; code not stated as released | arxiv.org/abs/2608.13679 | **reference**: the method `hair.flow` to `hair.strands` is written from |
| Strands2Cards (SIGGRAPH Asia 2025) | strands to cards; tested on Windows 11, CUDA 12.4, Blender 4.3 | **no licence stated** in the repository | github.com/kenji-tojo/strns2cards *(stored copy 2026-11-12)* | **reference only**: no code copied |
| Auto Hair Card Extraction / DiffHairCard (SIGGRAPH Asia 2025) | strands to cards with shared textures, a cap and crossed cards | no code found | arxiv.org/abs/2505.18805 | **reference only** |
| HairCS (September 2026) | cards back to strands | paper | arxiv.org/abs/2609.16465 | **reference only** |
| Blender hair curves and procedural hair nodes | grooming, interpolation, clump, curl, braid | GPL, built in | Blender | **use** |
| Hair cards from curves (D. Bystedt), free Geometry Nodes set-up | curves to cards | no licence stated where it is published ($0+ on Gumroad) or in the articles about it | 3dbystedt.gumroad.com/l/hairCardsFromCurves · cgchannel.com · 80.lv, 2026-12-10 | **reference only** |
| Cardify, Tuftwork, Simple Hair Cards, others (paid) | strands to cards, atlas | GPL (as listed) | superhivemarket.com | **reference** |
| Keratin, Hair Card Studio (paid) | card sets, atlas, bake, export | MIT (as listed) | superhivemarket.com/products/hair-card-studio | **reference** |
| Wiggle Bones, VRM add-on (installed) | sway in Blender, spring bones as a reference | GPL; VRM add-on MIT or GPL-3.0 | the forge's `docs/BLENDER_ADDONS.md` | **use** as tools |
| Godot `SpringBoneSimulator3D` | sway for hair, cloth, tails, with its own colliders | part of the engine (4.4 and later) | docs.godotengine.org | **use** |
| Godot standard material: anisotropy, alpha hash | hair sheen and soft cut-out | part of the engine | godotforums.org threads; engine docs | **use** |
| Library hair already on the machine | ready hairstyles | eleven CC-BY 4.0 (credit), twelve Fab Standard License, none marked for one engine only | the forge's `docs/BLENDER_ADDONS.md` (2026-11-27) | **use, with conditions** |

### 6.2 The no-training method in detail (arXiv 2608.13679)

Read from the paper's HTML on 2026-12-10; this is a summary in our own words for whoever builds
`hair.flow`, `hair.field` and `hair.strands`.

1. **Mesh.** An image-to-3D model makes a head mesh. The hair is found from the texture, the largest
   connected piece kept. The mesh is lined up on a template bust (bounding boxes, then face landmarks cast
   back into 3D, scaled by the distance between the eyes). Bust subtracted gives a closed hair mesh; the
   bust's scalp gives the boundary.
2. **Six views.** Untextured renders at 1024: front, left, back, right, two from above. A multimodal model
   turns each into a grayscale picture that makes the strand flow clear. A structure tensor (Gaussian
   smoothing, kernel about 19) gives a direction per pixel.
3. **Onto the surface.** Each pixel's direction is cast along its camera ray onto the face it hits and laid
   in that face's plane. Directions are kept without sign (as d·dᵀ) and averaged per vertex, nearer pixels
   counting more; the main eigenvector is the vertex's direction.
4. **Marks.** The multimodal model marks one parting line per view and masks tied structures (bun,
   ponytail). Parting marks are projected to the scalp, fitted as polylines and merged when their directions
   differ by under 15 degrees and their ends are close. The area between a parting and a tie is "gathering";
   the rest is loose.
5. **Graph.** About ten thousand points: surface vertices plus samples filling the volume, joined to nearest
   neighbours; edges that cross the parting (extended down to the scalp as a barrier) are cut.
6. **Three passes.** (I) fill unseen surface directions smoothly, pinned near the parting. (II) give
   directions a sign: gathering flows to its tie, a tie flows away from it, loose hair flows down. (III)
   solve for the volume, softly tied to the surface answer and firmly tied to "out of the scalp" at the
   scalp. Conjugate gradients, up to 2,000 steps.
7. **Tracing.** Seed on the scalp, step along the blended direction of nearby points until the hair's edge.
   Then for every volume point no strand passes near, seed there and trace both ways.

Reported: about 20 minutes a model on a 32 GB card, of which 8 minutes is tracing 50,000 strands in Python;
5,000 graph points made tracing fail and 100,000 gave nothing more than the default. Fails on tight curls
and braids. Its mesh and guidance models were closed services; here they are TRELLIS.2, the local picture
model, and the assistant.

### 6.3 What Polysmith writes itself

- Hair split from the wrapped template (the template is the scalp).
- Flow from the shell's own colour as well as from a "strands made clear" picture, scored against each other.
- Marks through the connector (`hair.mark`) and by drawing in the window.
- Field, tracing, clustering, strip fitting, texture drawing, atlas, cap and crossed strips.
- Bone chains and collider lists for the engine's spring bones.
- The rule that sends braids to "solid" and tight curls to the library.

## 7. Performance: mouths, faces, hands, motion

| Tool | Role | Licence as read | Read at | Verdict |
|---|---|---|---|---|
| Rhubarb Lip Sync 1.14.0 (the forge's audio-to-mouth-shape tool) | speech to mouth shapes | MIT; its dependencies MIT, BSD or similar; the lip-sync data it makes belongs to its user | github.com/DanielSWolf/rhubarb-lip-sync (LICENSE.md), 2026-12-10 | **use** |
| Montreal Forced Aligner (the program) | words to phonemes with timings | MIT | github.com/MontrealCorpusTools/Montreal-Forced-Aligner (LICENSE), 2026-12-10 | **use** (the program) |
| Montreal Forced Aligner's pretrained models and dictionaries | the models it runs with | each its own licence | — | **unread**; read when Phase 6 picks one |
| VOCAL (paper, 2022) | why speech mouth shapes do not suit singing: vowels carry it | paper | dgp.toronto.edu/projects/vocal | **reference**: the idea behind singing visemes |
| NVIDIA Audio2Face-3D | speech to whole-face animation | SDK MIT; training framework Apache; weights NVIDIA Open Model License, marked ready for commercial use | github.com/NVIDIA/Audio2Face-3D · huggingface.co/nvidia/Audio2Face-3D-v2.3-Mark | **use, with conditions**; optional |
| MediaPipe Hand Landmarker | 21 points a hand from a picture | Apache-2.0 per repackagers | developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker | **use**; save the model card |
| GodotARKit | the 52 shapes straight into the engine | MIT | digitalproduction.com (December 2025) | **use**; optional |
| Kimodo (NVIDIA) | motion from words; 700 hours of commercially-friendly capture; one skeleton per model | code Apache-2.0; weights NVIDIA Open Model License, marked ready for commercial use | huggingface.co/nvidia/Kimodo-G1-RP-v1 and sister cards | **use, with conditions**; optional |
| HY-Motion 1.0 (Tencent) | motion from words | community licence: not in the EU, the UK or South Korea, and outputs may not be used there | the licence text supplied by the owner | **no** for a game sold worldwide |
| FlashMotion, ETHead, SemanticFace (papers) | motion, speech-driven face, face capture | project pages or papers only | arxiv.org/abs/2611.13626 · 2608.01605 · 2603.14827 | **reference only** |

## 8. The game engine side

| Tool | Role | Licence as read | Read at | Verdict |
|---|---|---|---|---|
| digital_human (RoboPoets) | skin shader with a wrinkle system; eye shader and model | MIT; art CC0 except where its credits say | github.com/RoboPoets/digital_human | **use** as a start |
| HumanShaders (MatMADNESS) | skin, eye and eye-wetness shaders for Godot 4.5 | MIT | 80.lv article · github.com/matmadness/HumanShaders | **use** as a start |
| three.js | the window's 3D view | MIT (well known; save the file) | — | **use** |
| The MCP Python library | the connector | as the forge's `requirements-mcp.txt` already uses | — | **use** |

Engine facts the plan relies on, as read:

- Automatic levels of detail made at import are used too early and damage animated meshes; the fix people
  use is to switch it off at import (Godot issue 72998 and several forum threads).
- A mesh with hundreds of shapes costs a great deal of video memory because every shape is stored for every
  vertex (Godot forum, "Extreme VRAM use for meshes with blendshapes"). Hence shapes on the head mesh only.
- Subsurface scattering has a skin mode (`sss_mode_skin`).

## 8a. Second pass (2026-12-10): what the plan was missing

Read on 2026-12-10 unless a stored-copy date is given. "Patent look" says whether one has been done.

### Marks, parts and judging

| Tool or paper | Role | Licence as read | Read at | Verdict | Patent look |
|---|---|---|---|---|---|
| Segment Any Mesh, SAMesh (arXiv 2408.13679) | mesh parts with no training: render the mesh from many sides, mask each picture with a 2D segmentation model, join masks that show the same part across views | paper; its code's licence not read | arxiv.org/pdf/2408.13679 | **reference**; the lifting is **written here** (`mark.lift`) | university authors; not done |
| DirectPart (January 2026) | parts by name with no training: views from all round, a segmentation model prompted with the part names, masks cast onto the surface by ray, each face takes the majority | paper | sciencedirect.com/science/article/pii/S2590005626004820 | **reference**; **written here** (`mark.parts`) | not done |
| SAM 3 (Meta) | the segmentation model that takes words, for the `picture.segment` ability | SAM License (last updated 2025-11-19), the same as SAM 3D Body's: commercial allowed; the licence travels; no military, weapons or ITAR-controlled use | github.com/facebookresearch/sam3 (LICENSE), 2026-12-10 | **use, with conditions**; candidate for `picture.segment` *(was unread)* | — |
| A cross-model judge protocol for image-to-3D (arXiv 2606.18451) | how to make a look reliable: one fixed render set, two independent judges, every comparison asked in both orders and kept only if the answers agree; cheap geometry and picture-similarity scores were weak stand-ins | paper, CC BY 4.0 | arxiv.org/abs/2606.18451 | **reference**: the gate's rules | — |
| 3D-DefectBench (arXiv 2607.10826) | finds that a judge's reliability depends on the cameras, what it is shown and how the question is put, not only on the model; uses a fixed list of defect kinds | paper | arxiv.org/abs/2607.10826 | **reference**: the gate's named defect list (our own list) | — |

### Colour and texture

| Tool or paper | Role | Licence as read | Read at | Verdict | Patent look |
|---|---|---|---|---|---|
| Marigold IID Appearance v1-1 (ETH Zurich) | one picture to base colour, roughness and metal; works best with the long side at 768 | code Apache-2.0 (repository); weights CreativeML Open RAIL++-M (model card) | github.com/prs-eth/Marigold · huggingface.co/prs-eth/marigold-iid-appearance-v1-1 | **use, with conditions** (the licence's use restrictions travel); test first. Save the licence text. | — |
| Marigold IID Lighting v1-1 | one picture to base colour, diffuse shading and a leftover | CreativeML Open RAIL++-M (card metadata `openrail++`, and its Model Details link the licence text) | huggingface.co/prs-eth/marigold-iid-lighting-v1-1, 2026-12-10 | **use, with conditions**, as the appearance model *(was unread)* | — |
| UltraTex (SIGGRAPH Asia 2026, arXiv 2611.24941) | a mesh and one reference picture in; base colour and a metal-roughness map out; several views painted together by a picture model, then baked to the UVs | code MIT (repository LICENSE and README); the weights' page on ModelScope states no licence and does not say which backbone the weights are for (the code supports FLUX.1-dev, which is non-commercial, and FLUX.2-Klein 4B or 9B); a ComfyUI node pack for it is MIT | github.com/yiboz2001/UltraTex · modelscope.ai/models/Yibo-Zhang/UltraTex · github.com/visualbruno/ComfyUI-UltraTex, 2026-12-10 | code **use**; weights still **unread** (no licence stated at the source); test for `mesh.repaint` | — |
| SUPRA-Tex (Huawei and others) | picture to textured model; can texture an existing mesh | a write-up reports MIT, with its material adapter under a non-commercial research licence; not read at source | themenonlab.blog/blog/supra-tex-single-image-3d-relightable-pbr-texture | **no** as it stands | — |
| VISAGE (arXiv 2611.04712) | describes skin detail made by rule: fine noise for pores, a cell pattern for fine lines, slow noise for unevenness; roughness from curvature, occlusion and colour | paper | arxiv.org/pdf/2611.04712 | **reference**; **written here** (`head.skin_detail`) | not done |
| Tuned super-resolution for 4K face maps (arXiv 2611.21890) | 1K to 4K base colour and relief maps of faces | paper; needs registered face maps to train | arxiv.org/abs/2611.21890 | **reference only** (a training job) | — |
| PartUV (SIGGRAPH Asia 2025, arXiv 2511.16659) | UV unwrapping that follows parts: far fewer charts on generated meshes than the usual tools | paper CC BY 4.0; code Apache-2.0 except its bundled PartField code (preprocess_utils/partfield_official), which is under the NVIDIA License: non-commercial only | arxiv.org/abs/2511.16659 · github.com/EricWang12/PartUV (LICENSE), 2026-12-10 | **no** for the code as it stands; the idea (part first, then cut only where stretch demands) is **written here** from marks *(was unread)* | company authors; not done |

### Weights, correctives and cloth

| Tool or paper | Role | Licence as read | Read at | Verdict | Patent look |
|---|---|---|---|---|---|
| Robust Skin Weights Transfer via Weight Inpainting (Epic Games, SIGGRAPH Asia 2023) | weights from a body onto clothing in two steps: copy only where the match is trustworthy, then fill the rest by a smooth solve | the authors' sample code is MIT (repository LICENSE, read 2026-12-10); an unofficial Maya version is MIT; a free Blender add-on exists | dgp.toronto.edu/~rinat/projects/RobustSkinWeightsTransfer · github.com/rin-23/RobustSkinWeightsTransferCode | **reference**; **written here** (`body.weights_transfer`) | **needed** (company lab); **searched 2026-12-10**, see section 11 |
| Dem Bones (EA SEED) | turns any moving mesh with fixed topology into bones, weights and bone motion; the same method is reported inside two large animation packages | BSD 3-Clause (no patent clause in that licence) | ea.com/seed/news/open-source-dem-bones · github.com/electronicarts/dem-bones | **use** (`body.bake_sim`, `body.correctives`). Its command-line build links third-party libraries with their own licences: Eigen (MPL-2.0), tclap (MIT), the Autodesk FBX SDK (Autodesk's terms), Alembic, zlib (read 2026-12-10). Build the library, or read Autodesk's terms. | **needed** (company lab); **searched 2026-12-10**, see section 11 |
| Smooth Skinning Decomposition with Rigid Bones (Le and Deng, 2012) | the method inside Dem Bones | paper | via the Dem Bones pages | **reference** | with Dem Bones |
| Example-based rigging of helper bones (Mukai, 2015) | from pairs of a pose and the shape wanted, finds helper bones, their weights and a rule that drives them from the main skeleton | paper | ipsj.ixsq.nii.ac.jp (IPSJ-JNL5611009) | **reference**; **written here** (`body.correctives`) | not done |
| TERZI (arXiv 2611.38028) | each garment as its own mesh, from one picture and a body estimate; trained on synthetic data only | code and weights promised, not released; no licence; the body model is not named | arxiv.org/abs/2611.38028 (stored copy 2026-12-08) | **reference only**; watch | — |

### Motion

| Tool or paper | Role | Licence as read | Read at | Verdict | Patent look |
|---|---|---|---|---|---|
| World-coordinate motion from SAM 3D Body (preprint, winter 2025 to 2026) | makes the per-picture body model usable on video: a sliding-window fit in the body model's own numbers against flicker, and a floor found from foot contact, for a still camera | paper | researchgate.net/publication/399135170 · github.com/gaomingqi/sam-body4d/issues/6 | **reference**; **written here** (body from a camera) | not done |
| ExMR (arXiv 2610.26213) | body, hands and feet from one video, in world space | outputs SMPL-X; uses SAM 3D Body under the SAM License | github.com/twehrbein/ExMR | **no** (SMPL-X). Idea kept: fit the whole body first, then refine feet and hands. | — |
| Speech-to-gesture models (LiveGesture and others, 2026) | body gestures from speech audio | the ones found output SMPL-X motion | openaccess.thecvf.com (CVPR 2026) | **no** | — |

### Things that open

| Tool or paper | Role | Licence as read | Read at | Verdict | Patent look |
|---|---|---|---|---|---|
| PAct (SIGGRAPH Asia 2026, arXiv 2602.14965) | one picture to an object in parts with joint kind, axis and range; exports .glb and robot-description files; about 15 s an object | MIT (LICENSE); NOTICE: contains code from TRELLIS, SINGAPO and OmniPart (each MIT); its runtime dependencies and pretrained models (Blender/BlenderProc, DINOv2, TRELLIS weights, source datasets) keep their own licences. OmniPart is MIT (section 5) | github.com/Jai25239/PAct (LICENSE, NOTICE), 2026-12-10 | **use, with conditions**; test for `mesh.articulate`; read the downloaded weights' licences first *(was unread)* | — |

### Why the patent look exists

Geodesic voxel binding is a well-liked way to weight messy meshes and would suit generated ones. A United
States patent titled "Mesh skinning technique" (US 9,836,879 B2), assigned to Autodesk and shown as active,
names as inventors the two authors of that method's paper. Its claims were not read. Polysmith does not
build that method unless someone reads them and finds it clear.

## 9. Methods noted for later

**RigAnyFace** (no code). A neutral face mesh and a vector of facial action units go in; a network built on
DiffusionNet (which does not care how a mesh is triangulated) returns a 3D movement for every vertex for
that pose; running it for every action unit gives a set of shapes. A global encoder sees all parts at once,
which is how separate eyeballs are handled. For heads with no rig, a 2D animation model makes a posed
picture from a neutral one and an optical-flow model turns the difference into a training signal. It needs
artist-rigged heads as ground truth, so building it means gathering data and training.

**PIS** (code without a licence). Skin weights are tuned so that the surface at the midpoint between two
random poses stays close to the average of the surface at those two poses. No training, runs on one model at
a time, changes only the weights.

## 10. The early survey, checked

An early chatbot survey named sixteen papers by arXiv number. Fifteen were opened and exist as described
(one page could not be read). What changed on checking:

- Its blanket warning about FLAME is out of date: FLAME 2023 Open is CC-BY-4.0.
- Its top pick for face rigging (OmniFaceRig) has no code.
- Most 2026 papers it listed for retouching, quads and textures have no code.
- "QuadLoom" as a repository is a geometric remesher, not the agent the survey described.
- The SMPL, FLAME (older), MANO warning is right and is the main trap.
- MHR, SAM 3D Body, Puppeteer, UniRig, MediaPipe: as it said.

## 11. Phase 0 reading (2026-12-10)

Every row that was **unread** was opened at its source on 2026-12-10, except the QuadLoom paper (the fetch service's own
limit, twice; no phase uses it) and the Montreal Forced Aligner's models (Phase 6 picks one). Rows read from stored
copies were read again at the source. Every licence text that could be copied is in `docs/licences/`; the pages that
this build's network could not reach (MakeHuman's pages, the NVIDIA Open Model License, the Fab Standard License, the
MediaPipe model-card PDFs, the Hugging Face model cards) are saved by `fetch.bat` into `docs/licences/fetched/` on the
computer that runs it. The ledger Polysmith reads is `polysmith/licences.json`; each changed entry carries a
`ledger_change` line.

What changed on reading:

- ComfyUI: GPL-3.0 (was unread).
- The shipped workflow needs two more files than the table above listed: the DINOv3+NAF encoder (both models) and
  MoGe-2 (Pixal3D). NAF is Apache-2.0, MoGe-2 MIT. DINOv3's conditions now apply to TRELLIS.2 models too.
- Perm: MIT, not research-only. Hair20k, USC-HairSalon: non-commercial (no). HairStep: code MIT, checkpoints no.
- PartField: no (non-commercial). P3-SAM: no (territories). HoloPart, OmniPart: MIT.
- PIS: its code now has an MIT licence.
- Bystedt's hair cards: no licence stated (reference only).
- Rhubarb Lip Sync: MIT. Montreal Forced Aligner: MIT (its models still unread).
- Pixal3D: MIT, read live again; still MIT.
- MakeHuman Faceunits 01 and Visemes 01/02: their own pages state no licence; the asset-pack index lists them under
  "Functional asset packs (CC0)". Recorded as CC0 by the index; fetch.bat reports any licence file inside each zip.

### Second pass (section 8a), read 2026-12-10

- SAM 3: SAM License (as SAM 3D Body). Marigold IID Lighting: CreativeML Open RAIL++-M, as the appearance model.
  Marigold's code: Apache-2.0.
- UltraTex: code MIT; the weights' own page states no licence and no backbone, so the weights stay **unread**.
- PartUV: Apache-2.0 code that bundles PartField's code under NVIDIA's non-commercial licence: **no** as it stands.
- PAct: MIT, with a NOTICE naming TRELLIS, SINGAPO and OmniPart (all MIT) and pointing at the weights it downloads.
- The weight-transfer sample code: MIT. Dem Bones: BSD 3-Clause; its third-party list includes the Autodesk FBX SDK.
- Saved: `sam3__LICENSE`, `marigold__LICENSE.txt`, `partuv__LICENSE`, `pact__LICENSE`, `pact__NOTICE`,
  `robust_skin_weights_transfer__LICENSE`, `dem_bones__LICENSE.md`, `dem_bones__3RDPARTYLICENSES.md`,
  `ultratex__LICENSE`, `comfyui_ultratex__LICENSE`. Both Marigold cards were saved by `fetch.bat` into `docs/licences/fetched/`. The licence text the
  cards link to (stabilityai/stable-diffusion-2, LICENSE-MODEL) answers 401, a Hugging Face sign-in, so the Marigold
  repository's own copy is saved instead: `marigold__LICENSE-MODEL.txt` ("OpenRAIL++-M License", PRS, ETH Zurich). In
  that copy, Attachment A (Use Restrictions) holds only the placeholder "[insert use restrictions]". Recorded as found;
  no judgement made.
- The ledger Polysmith reads now carries `patent_look` on every entry: empty for a tool used as it is, "not done" for
  a method written here that has had no search yet, or the record of a search.

**Patent looks (records of a search, not legal advice; no judgement made).**

- *Robust Skin Weights Transfer via Weight Inpainting (Epic Games).* 2026-12-10, through a general web search engine;
  no patent database was queried directly. Words: "patent skin weights transfer inpainting Epic Games Abdrashitov";
  "patents.google.com "skin weights" transfer garment inpainting Epic Games". Turned up: the paper's project page,
  preprint and slides; an unofficial Maya plug-in; Unreal Engine documentation naming an "InpaintWeights" transfer
  method based on the paper. No patent or patent application appeared. Still to do: a search of a patent database.
- *Dem Bones / Smooth Skinning Decomposition with Rigid Bones (EA SEED).* 2026-12-10, the same way. Words: "Electronic
  Arts patent smooth skinning decomposition rigid bones Binh Le"; "patents.google.com skinning decomposition "linear
  blend skinning" Electronic Arts bone transformations example poses". Turned up: the 2012 paper (University of
  Houston authors), EA SEED's Dem Bones announcement and repository, a University of Houston story on the method's use
  in games, later EA SEED papers on Direct Delta Mush. No patent or patent application appeared. Still to do: a search
  of a patent database.
- Not asked for in this pass, noted: the hair-strand method (arXiv 2608.13679) is from a company studio, so under
  the plan's section 11 it needs a patent look before Phase 3 builds it; its entry says "not done".

### Still to read

The QuadLoom paper (arXiv 2612.09587), the Montreal Forced Aligner's pretrained models, and UltraTex's weights. None is
used by Phases 1 to 3.

## 11a. What section 11 listed before Phase 0

Every row marked **unread** above, and, saved as files: the Pixal3D licence, the MediaPipe model cards, the
SAM License, the DINOv3 License, the NVIDIA Open Model License, the Fab Standard License, each MakeHuman
pack's own licence page, and the ICT-FaceKit licence file.

From section 8a: the CreativeML Open RAIL++-M text (for Marigold), the Marigold lighting model's card, the
Dem Bones licence and its third-party list, the licence files of PAct, UltraTex, PartUV, PartField and the
weight-transfer sample code, and SAM 3's licence. None of these blocks Phase 0 to 3 except Marigold, which
Phase 2 uses.
