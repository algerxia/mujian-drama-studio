"""ComfyUI API 格式工作流（SDXL 文生图、Wan2.2 TI2V-5B 图生视频）。"""
from __future__ import annotations

from typing import Any

NEGATIVE = (
    "low quality, blurry, deformed, extra fingers, bad anatomy, bad hands, disfigured, watermark, "
    "text, letters, words, subtitles, logo, anime, cartoon, illustration, painting, drawing, 3d render, "
    "fantasy, wings, armor, hanfu, qing dynasty costume, imperial palace, modern car, modern clothing"
)


def sdxl_t2i_workflow(
    *,
    prompt: str,
    negative: str = NEGATIVE,
    width: int = 768,
    height: int = 1344,
    seed: int = 42,
    ckpt: str = "RealVisXL_V4.0.safetensors",
    steps: int = 25,
    cfg: float = 6.0,
    filename_prefix: str = "drama/shot",
    reference_image: str = "",
    ipadapter_model: str = "ip-adapter-plus-face_sdxl_vit-h.safetensors",
    clip_vision_model: str = "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors",
    ipadapter_weight: float = 0.55,
    reference_image_2: str = "",
    ipadapter_model_2: str = "ip-adapter-plus_sdxl_vit-h.safetensors",
    ipadapter_weight_2: float = 0.35,
) -> dict[str, Any]:
    wf: dict[str, Any] = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}},
        "4": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": int(width), "height": int(height), "batch_size": 1},
        },
        "5": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "seed": int(seed),
                "steps": int(steps),
                "cfg": float(cfg),
                "sampler_name": "dpmpp_2m",
                "scheduler": "karras",
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
                "denoise": 1.0,
            },
        },
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": filename_prefix}},
    }
    current_model: list[str] | str = ["1", 0]
    if reference_image:
        wf["10"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": clip_vision_model}}
        wf["11"] = {"class_type": "LoadImage", "inputs": {"image": reference_image}}
        wf["12"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": ipadapter_model}}
        wf["13"] = {
            "class_type": "IPAdapterAdvanced",
            "inputs": {
                "model": ["1", 0],
                "ipadapter": ["12", 0],
                "image": ["11", 0],
                "clip_vision": ["10", 0],
                "weight": float(ipadapter_weight),
                "weight_type": "linear",
                "combine_embeds": "concat",
                "start_at": 0.0,
                "end_at": 1.0,
                "embeds_scaling": "V only",
            },
        }
        current_model = ["13", 0]
    if reference_image_2:
        if "10" not in wf:
            wf["10"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": clip_vision_model}}
        wf["14"] = {"class_type": "LoadImage", "inputs": {"image": reference_image_2}}
        wf["15"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": ipadapter_model_2}}
        wf["16"] = {
            "class_type": "IPAdapterAdvanced",
            "inputs": {
                "model": current_model,
                "ipadapter": ["15", 0],
                "image": ["14", 0],
                "clip_vision": ["10", 0],
                "weight": float(ipadapter_weight_2),
                "weight_type": "linear",
                "combine_embeds": "concat",
                "start_at": 0.0,
                "end_at": 1.0,
                "embeds_scaling": "V only",
            },
        }
        current_model = ["16", 0]
    wf["5"]["inputs"]["model"] = current_model
    return wf


def wan22_i2v_workflow(
    *,
    image_name: str,
    prompt: str,
    negative: str = NEGATIVE,
    width: int = 704,
    height: int = 1280,
    length: int = 97,
    fps: int = 24,
    seed: int = 42,
    unet: str = "wan2.2_ti2v_5B_fp16.safetensors",
    clip: str = "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
    vae: str = "wan2.2_vae.safetensors",
    steps: int = 20,
    cfg: float = 5.0,
    shift: float = 8.0,
    filename_prefix: str = "drama/video",
) -> dict[str, Any]:
    # 帧数需满足 4n+1，且不小于 17
    length = max(17, int(length))
    length = ((length - 1) // 4) * 4 + 1
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
        "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": float(shift)}},
        "7": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "8": {
            "class_type": "Wan22ImageToVideoLatent",
            "inputs": {
                "vae": ["3", 0],
                "width": int(width),
                "height": int(height),
                "length": int(length),
                "batch_size": 1,
                "start_image": ["7", 0],
            },
        },
        "9": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["6", 0],
                "seed": int(seed),
                "steps": int(steps),
                "cfg": float(cfg),
                "sampler_name": "uni_pc",
                "scheduler": "simple",
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["8", 0],
                "denoise": 1.0,
            },
        },
        "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}},
        "11": {"class_type": "CreateVideo", "inputs": {"images": ["10", 0], "fps": int(fps)}},
        "12": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["11", 0],
                "filename_prefix": filename_prefix,
                "format": "mp4",
                "codec": "h264",
            },
        },
    }


def wan22_t2v_workflow(
    *,
    prompt: str,
    negative: str = NEGATIVE,
    width: int = 704,
    height: int = 1280,
    length: int = 97,
    fps: int = 24,
    seed: int = 42,
    unet: str = "wan2.2_ti2v_5B_fp16.safetensors",
    clip: str = "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
    vae: str = "wan2.2_vae.safetensors",
    steps: int = 20,
    cfg: float = 5.0,
    shift: float = 8.0,
    filename_prefix: str = "drama/t2v",
) -> dict[str, Any]:
    wf = wan22_i2v_workflow(
        image_name="",
        prompt=prompt,
        negative=negative,
        width=width,
        height=height,
        length=length,
        fps=fps,
        seed=seed,
        unet=unet,
        clip=clip,
        vae=vae,
        steps=steps,
        cfg=cfg,
        shift=shift,
        filename_prefix=filename_prefix,
    )
    # 去掉 LoadImage 与 start_image，使用 Wan22ImageToVideoLatent 无条件空 latent
    wf.pop("7", None)
    wf["8"]["inputs"].pop("start_image", None)
    return wf
