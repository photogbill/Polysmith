"""A FLUX.2 [klein] 4B ComfyUI graph built in code, with pictures as references (an edit). Copied from RPG_Forge
(forge/engines/flux2_graph.py and the reference chain of forge/threed/portraitpaint.py), MIT, the same owner's.

    UNETLoader (klein) -> CLIPLoader (Qwen3 4B, type flux2) -> CLIPTextEncode -> ReferenceLatent per picture (each on the
    one before) -> CFGGuider (distilled: cfg 1, the negative zeroed) -> SamplerCustomAdvanced (euler, Flux2Scheduler)
    -> VAEDecode (FLUX.2 VAE) -> SaveImage

Only the 4B models are Apache-2.0; the 9B ones are not for commercial work, so `edit` refuses a model name with 9b in it.
"""
from __future__ import annotations

UNET = "flux-2-klein-4b.safetensors"
TEXT_ENCODER = "qwen_3_4b.safetensors"
VAE = "flux2-vae.safetensors"
LICENCE_KEYS = ["comfyui", "flux2_klein_4b", "qwen3_4b", "flux2_vae"]


def edit(refs: list[str], words: str, seed: int, width: int, height: int, prefix: str, unet: str = UNET,
         text_encoder: str = TEXT_ENCODER, vae: str = VAE, steps: int = 8, denoise: float = 1.0) -> dict:
    """denoise below 1 starts from the first picture itself (scaled to width x height) instead of blank noise, so the
    result keeps its framing: the picture model can change colours, not move the object."""
    if "9b" in unet.lower():
        raise ValueError("the klein 9B models are not for commercial work; use the 4B")
    distilled = "base" not in unet.lower()
    cfg = 1.0 if distilled else 5.0
    g: dict = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": text_encoder, "type": "flux2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": words, "clip": ["2", 0]}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": int(width), "height": int(height), "batch_size": 1}},
        "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed)}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "9": {"class_type": "Flux2Scheduler", "inputs": {"steps": int(steps), "width": int(width), "height": int(height)}},
    }
    cond = ["4", 0]
    for i, name in enumerate(refs):
        a = 40 + i * 10
        g[str(a)] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g[str(a + 1)] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": [str(a), 0], "upscale_method": "lanczos",
                                                                              "megapixels": 1.0, "resolution_steps": 1}}
        g[str(a + 2)] = {"class_type": "VAEEncode", "inputs": {"pixels": [str(a + 1), 0], "vae": ["3", 0]}}
        g[str(a + 3)] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": cond, "latent": [str(a + 2), 0]}}
        cond = [str(a + 3), 0]
    g["5"] = ({"class_type": "ConditioningZeroOut", "inputs": {"conditioning": cond}} if distilled else
              {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}})
    g["10"] = {"class_type": "CFGGuider", "inputs": {"cfg": cfg, "model": ["1", 0], "positive": cond, "negative": ["5", 0]}}
    g["11"] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["7", 0], "guider": ["10", 0], "sampler": ["8", 0],
                                                                 "sigmas": ["9", 0], "latent_image": ["6", 0]}}
    if refs and float(denoise) < 1.0:
        g["14"] = {"class_type": "ImageScale", "inputs": {"image": ["40", 0], "upscale_method": "lanczos",
                                                          "width": int(width), "height": int(height), "crop": "disabled"}}
        g["15"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["14", 0], "vae": ["3", 0]}}
        g["16"] = {"class_type": "SplitSigmasDenoise", "inputs": {"sigmas": ["9", 0], "denoise": float(denoise)}}
        g["11"]["inputs"]["sigmas"] = ["16", 1]        # the low end of the schedule only
        g["11"]["inputs"]["latent_image"] = ["15", 0]
    g["12"] = {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}}
    g["13"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["12", 0]}}
    return g
