"""CatVTON try-on endpoint on Modal. Scales to zero; bills only while a request runs.

Deploy:  modal deploy deploy/catvton_modal.py
"""

import base64
import io
import sys

import modal

SPACE = "https://huggingface.co/spaces/zhengchong/CatVTON"
BASE = "booksforcharlie/stable-diffusion-inpainting"
VAE = "stabilityai/sd-vae-ft-mse"
ATTN = "zhengchong/CatVTON"
DETECTRON2 = "8b61e102e7708427e039ecd9691bf159f4d34e5d"


def download_weights() -> None:
    """Bake model weights into the image so cold starts skip the download."""
    from huggingface_hub import snapshot_download

    snapshot_download(BASE, allow_patterns=["scheduler/*", "unet/*", "feature_extractor/*", "safety_checker/*", "model_index.json"])
    snapshot_download(VAE)
    snapshot_download(ATTN, allow_patterns=["mix-48k-1024/*", "DensePose/*", "SCHP/*"])


image = (
    modal.Image.from_registry("nvidia/cuda:12.4.1-devel-ubuntu22.04", add_python="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    .pip_install(
        "torch==2.5.1", "torchvision==0.20.1", "numpy<2", "diffusers==0.31.0", "transformers==4.46.3",
        "accelerate==1.1.1", "huggingface_hub==0.26.2", "opencv-python-headless", "scikit-image", "scipy",
        "fvcore", "cloudpickle", "omegaconf", "pycocotools", "av", "peft", "pillow", "fastapi[standard]",
    )
    .env({
        "FORCE_CUDA": "1",  # build detectron2's CUDA ops without a GPU
        "TORCH_CUDA_ARCH_LIST": "8.6;8.9",
        # add_python's interpreter was built with clang; link with the image's gcc instead
        "CC": "gcc",
        "CXX": "g++",
        "LDSHARED": "gcc -pthread -shared",
        "LDCXXSHARED": "g++ -pthread -shared",
    })
    .run_commands(
        f"GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 {SPACE} /catvton",
        "ln -sf /usr/bin/gcc /usr/local/bin/clang && ln -sf /usr/bin/g++ /usr/local/bin/clang++",
        "pip install --upgrade pip 'setuptools<81' wheel ninja",
        f"pip install --no-build-isolation 'git+https://github.com/facebookresearch/detectron2.git@{DETECTRON2}'",
    )
    .run_function(download_weights)
)

app = modal.App("try-it-on-catvton", image=image)


@app.cls(gpu="L4", scaledown_window=120, max_containers=1, timeout=600)
class CatVTON:
    @modal.enter()
    def load(self) -> None:
        """Load the mask-based CatVTON pipeline and its auto-masker once per container."""
        import torch

        torch.jit.script = lambda f: f  # detectron2 needs this before import
        sys.path.insert(0, "/catvton")
        from diffusers.image_processor import VaeImageProcessor
        from huggingface_hub import snapshot_download
        from model.cloth_masker import AutoMasker
        from model.pipeline import CatVTONPipeline

        attn = snapshot_download(ATTN, allow_patterns=["mix-48k-1024/*", "DensePose/*", "SCHP/*"])
        self.pipe = CatVTONPipeline(base_ckpt=BASE, attn_ckpt=attn, attn_ckpt_version="mix", weight_dtype=torch.bfloat16, device="cuda")
        self.masker = AutoMasker(densepose_ckpt=f"{attn}/DensePose", schp_ckpt=f"{attn}/SCHP", device="cuda")
        self.blur = VaeImageProcessor(vae_scale_factor=8, do_normalize=False, do_binarize=True, do_convert_grayscale=True).blur

    @modal.fastapi_endpoint(method="POST", requires_proxy_auth=True)
    def tryon(self, req: dict):
        """Take base64 person and garment images plus cloth_type; return the try-on as PNG."""
        import torch
        from fastapi import Response
        from PIL import Image
        from utils import resize_and_crop, resize_and_padding

        size = (768, 1024)
        person = resize_and_crop(Image.open(io.BytesIO(base64.b64decode(req["person"]))).convert("RGB"), size)
        cloth = resize_and_padding(Image.open(io.BytesIO(base64.b64decode(req["garment"]))).convert("RGB"), size)
        mask = self.blur(self.masker(person, req.get("cloth_type", "upper"))["mask"], blur_factor=9)
        seed = int(req.get("seed", 42))
        out = self.pipe(
            image=person,
            condition_image=cloth,
            mask=mask,
            num_inference_steps=int(req.get("steps", 35)),
            guidance_scale=float(req.get("guidance", 2.5)),
            generator=torch.Generator(device="cuda").manual_seed(seed) if seed != -1 else None,
        )[0]
        buf = io.BytesIO()
        out.save(buf, format="PNG")
        return Response(content=buf.getvalue(), media_type="image/png")
