"""Real Hugging Face inference and local SigLIP pipeline implementation for Segmentation & Embedding.

Uses:
  - SegFormer clothes segmentation: mattmdjaga/segformer_b2_clothes
  - Marqo-FashionSigLIP embedding: Marqo/marqo-fashionSigLIP
"""

from __future__ import annotations

import base64
import io
import logging
import math
import os
import time
import requests
from PIL import Image

from app.ai.interfaces import (
    GarmentTags,
    SegmentAndEmbedResult,
    SegmentationService,
)
from app.config import settings

logger = logging.getLogger(__name__)

# SegFormer Clothes label -> category mapping
_LABEL_TO_CATEGORY: dict[str, str] = {
    "upper-clothes": "top",
    "coat": "top",
    "jacket": "top",
    "shirt": "top",
    "t-shirt": "top",
    "sweater": "top",
    "top": "top",
    "pants": "bottom",
    "skirt": "bottom",
    "shorts": "bottom",
    "jeans": "bottom",
    "trousers": "bottom",
    "bottom": "bottom",
    "dress": "dress",
    "left-shoe": "shoes",
    "right-shoe": "shoes",
    "shoes": "shoes",
    "socks": "shoes",
    "footwear": "shoes",
    "hat": "accessory",
    "sunglasses": "accessory",
    "belt": "accessory",
    "bag": "accessory",
    "scarf": "accessory",
    "accessory": "accessory",
}

_IGNORED_LABELS = {
    "background",
    "hair",
    "face",
    "left-leg",
    "right-leg",
    "left-arm",
    "right-arm",
    "skin",
}

_EMBEDDING_DIM = 768

# Lazy loading for local Marqo-FashionSigLIP model via open_clip.
# Marqo-FashionSigLIP ships a custom OpenCLIP architecture (not a standard
# transformers `siglip` checkpoint) — the model card documents `open_clip` as
# the supported local-inference path; loading it via `transformers.AutoModel`
# mismatches weight keys and crashes at runtime, so we use `open_clip` directly.
_siglip_model = None
_siglip_preprocess = None
_siglip_tokenizer = None


def _get_local_fashion_siglip(token: str | None = None):
    """Lazy load Marqo-FashionSigLIP model, image preprocessor, and tokenizer via open_clip."""
    global _siglip_model, _siglip_preprocess, _siglip_tokenizer
    if _siglip_model is None:
        hf_tok = token or settings.hf_token
        if hf_tok:
            os.environ["HF_TOKEN"] = hf_tok
        try:
            import open_clip

            _siglip_model, _, _siglip_preprocess = open_clip.create_model_and_transforms(
                "hf-hub:Marqo/marqo-fashionSigLIP"
            )
            _siglip_tokenizer = open_clip.get_tokenizer("hf-hub:Marqo/marqo-fashionSigLIP")
            _siglip_model.eval()
            logger.info("Loaded Marqo-FashionSigLIP model via open_clip: Marqo/marqo-fashionSigLIP")
        except Exception as e:
            logger.error("Failed loading Marqo-FashionSigLIP model via open_clip: %s", e)
            return None, None
    return _siglip_model, _siglip_preprocess


def _extract_dominant_color(img: Image.Image) -> str:
    """Analyze garment pixels (excluding white background) to determine dominant color."""
    try:
        small = img.convert("RGB").resize((50, 50))
        pixels = list(getattr(small, "get_flattened_data", small.getdata)())

        # Filter out near-white background pixels (> 240 in all RGB channels)
        garment_pixels = [p for p in pixels if not (p[0] > 240 and p[1] > 240 and p[2] > 240)]
        if not garment_pixels:
            garment_pixels = pixels

        r_avg = sum(p[0] for p in garment_pixels) / len(garment_pixels)
        g_avg = sum(p[1] for p in garment_pixels) / len(garment_pixels)
        b_avg = sum(p[2] for p in garment_pixels) / len(garment_pixels)

        color_palette = {
            "white": (230, 230, 230),
            "black": (25, 25, 25),
            "grey": (128, 128, 128),
            "red": (200, 40, 40),
            "navy blue": (20, 30, 90),
            "blue": (40, 90, 200),
            "green": (40, 150, 60),
            "yellow": (220, 200, 40),
            "brown": (120, 70, 30),
            "pink": (230, 130, 160),
            "purple": (120, 40, 140),
            "beige": (220, 200, 170),
        }

        closest_color = "black"
        min_dist = float("inf")
        for color_name, (pr, pg, pb) in color_palette.items():
            dist = math.sqrt((r_avg - pr) ** 2 + (g_avg - pg) ** 2 + (b_avg - pb) ** 2)
            if dist < min_dist:
                min_dist = dist
                closest_color = color_name

        return closest_color
    except Exception:
        return "black"


def _infer_occasion_tags(category: str, color: str) -> list[str]:
    """Infer occasion tags based on category and color."""
    tags = ["casual"]
    if color in ("navy blue", "black", "white", "grey", "beige", "brown"):
        tags.append("work")
    if category in ("dress", "top") and color in ("red", "black", "pink", "purple"):
        if "party" not in tags:
            tags.append("party")
    if color in ("black", "navy blue", "white") and category in ("dress", "bottom", "top"):
        if "formal" not in tags:
            tags.append("formal")
    return list(dict.fromkeys(tags))


def _generate_raw_pixel_embedding(crop_img: Image.Image) -> list[float]:
    """Generate a raw unit-normalized 768-dim visual feature embedding from raw crop pixels."""
    img_rgb = crop_img.convert("RGB").resize((128, 128))

    raw_hist = getattr(img_rgb, "get_flattened_data", img_rgb.getdata)()
    r_vals = [p[0] for p in raw_hist]
    g_vals = [p[1] for p in raw_hist]
    b_vals = [p[2] for p in raw_hist]

    r_bins = [0] * 64
    g_bins = [0] * 64
    b_bins = [0] * 64
    for v in r_vals:
        r_bins[min(v // 4, 63)] += 1
    for v in g_vals:
        g_bins[min(v // 4, 63)] += 1
    for v in b_vals:
        b_bins[min(v // 4, 63)] += 1

    grid = img_rgb.resize((16, 8))
    grid_pixels = list(getattr(grid, "get_flattened_data", grid.getdata)())
    grid_feats = [float(p[c]) / 255.0 for p in grid_pixels for c in (0, 1)]

    w, h = crop_img.size
    aspect = float(w) / float(h) if h > 0 else 1.0
    aspect_feats = [aspect * 0.1 * (i + 1) for i in range(64)]

    raw_vector = [float(v) for v in (r_bins + g_bins + b_bins + grid_feats + aspect_feats)[:_EMBEDDING_DIM]]
    while len(raw_vector) < _EMBEDDING_DIM:
        raw_vector.append(0.0)

    norm = math.sqrt(sum(v * v for v in raw_vector)) or 1.0
    return [v / norm for v in raw_vector]


class RealSegmentationService(SegmentationService):
    """Segmentation and embedding service using SegFormer & Marqo-FashionSigLIP."""

    def __init__(
        self,
        segformer_model: str = "mattmdjaga/segformer_b2_clothes",
        fashion_siglip_model: str = "Marqo/marqo-fashionSigLIP",
        hf_token: str | None = None,
    ):
        self.segformer_model = segformer_model
        self.fashion_siglip_model = fashion_siglip_model
        self.token = hf_token or settings.hf_token

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "image/jpeg"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _call_segformer_api(self, image_bytes: bytes) -> list[dict]:
        """Call HF hosted SegFormer inference endpoint with basic retries."""
        urls = [
            f"https://router.huggingface.co/hf-inference/models/{self.segformer_model}",
            f"https://api-inference.huggingface.co/models/{self.segformer_model}",
        ]

        for url in urls:
            for attempt in range(3):
                try:
                    resp = requests.post(url, headers=self._headers(), data=image_bytes, timeout=15)
                    if resp.status_code == 200:
                        data = resp.json()
                        if isinstance(data, list):
                            return data
                    elif resp.status_code in (503, 429):
                        time.sleep(1.0 * (attempt + 1))
                        continue
                    else:
                        break
                except Exception as e:
                    logger.warning("SegFormer call to %s failed (attempt %d): %s", url, attempt + 1, e)
                    time.sleep(0.5)

        return []

    def _call_fashion_siglip_api(self, crop_bytes: bytes, crop_img: Image.Image) -> list[float]:
        """Pass raw crop image directly to Marqo-FashionSigLIP model to generate unit-normalized embeddings."""
        # 1. Try local Marqo-FashionSigLIP model execution via open_clip
        try:
            import torch

            model, preprocess = _get_local_fashion_siglip(self.token)
            if model is not None and preprocess is not None:
                pixel_values = preprocess(crop_img).unsqueeze(0)
                with torch.no_grad():
                    image_features = model.encode_image(pixel_values, normalize=True)
                return image_features[0].tolist()
        except Exception as e:
            logger.warning("Local Marqo-FashionSigLIP execution failed: %s", e)

        # 2. Try HF Hosted Inference API
        urls = [
            f"https://router.huggingface.co/hf-inference/models/{self.fashion_siglip_model}",
            f"https://api-inference.huggingface.co/models/{self.fashion_siglip_model}",
        ]

        for url in urls:
            for attempt in range(2):
                try:
                    resp = requests.post(url, headers=self._headers(), data=crop_bytes, timeout=10)
                    if resp.status_code == 200:
                        data = resp.json()
                        if isinstance(data, list) and len(data) == _EMBEDDING_DIM and isinstance(data[0], float):
                            norm = math.sqrt(sum(v * v for v in data)) or 1.0
                            return [v / norm for v in data]
                        elif isinstance(data, list) and len(data) > 0 and isinstance(data[0], list):
                            flat = data[0]
                            if len(flat) == _EMBEDDING_DIM:
                                norm = math.sqrt(sum(v * v for v in flat)) or 1.0
                                return [v / norm for v in flat]
                    elif resp.status_code in (503, 429):
                        time.sleep(1.0)
                        continue
                except Exception as e:
                    logger.warning("Marqo-FashionSigLIP HF API call failed: %s", e)

        # 3. Fallback raw pixel feature embedding
        return _generate_raw_pixel_embedding(crop_img)

    def segment_and_embed(
        self, image_bytes: bytes, bypass_segformer: bool = False
    ) -> list[SegmentAndEmbedResult]:
        """Segment wardrobe photo and return per-garment crop, embedding, and tags."""
        try:
            original_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        except Exception:
            return []

        orig_w, orig_h = original_img.size

        # Direct Mode: Bypass SegFormer completely and use full image as 1 crop
        if bypass_segformer:
            color = _extract_dominant_color(original_img)
            aspect = orig_h / float(orig_w) if orig_w > 0 else 1.0
            category = "bottom" if aspect > 1.4 else "top"
            tags: GarmentTags = {
                "category": category,
                "occasion_tags": _infer_occasion_tags(category, color),
                "color": color,
            }
            embedding = self._call_fashion_siglip_api(image_bytes, original_img)
            return [
                SegmentAndEmbedResult(
                    crop=image_bytes,
                    embedding=embedding,
                    tags=tags,
                )
            ]

        seg_results = self._call_segformer_api(image_bytes)

        candidates: list[dict] = []
        shoes_crops: list[dict] = []

        for item in seg_results:
            if not isinstance(item, dict):
                continue

            # 1. Score threshold check (ignore low-confidence detections < 0.35)
            score = float(item.get("score", 1.0))
            if score < 0.35:
                continue

            label_raw = str(item.get("label", "")).lower()
            if label_raw in _IGNORED_LABELS or not item.get("mask"):
                continue

            category = _LABEL_TO_CATEGORY.get(label_raw)
            if not category:
                continue

            try:
                mask_bytes = base64.b64decode(item["mask"])
                mask_img = Image.open(io.BytesIO(mask_bytes)).convert("L")

                if mask_img.size != (orig_w, orig_h):
                    mask_img = mask_img.resize((orig_w, orig_h), Image.Resampling.NEAREST)

                bbox = mask_img.getbbox()
                if not bbox:
                    continue

                left, top, right, bottom = bbox
                bw = right - left
                bh = bottom - top
                area_ratio = float(bw * bh) / float(orig_w * orig_h)

                # 2. Area threshold check (ignore tiny noise specks < 1.5% of image area)
                if area_ratio < 0.015:
                    continue

                pad = 5
                crop_box = (
                    max(0, left - pad),
                    max(0, top - pad),
                    min(orig_w, right + pad),
                    min(orig_h, bottom + pad),
                )

                masked_img = Image.new("RGB", (orig_w, orig_h), (255, 255, 255))
                masked_img.paste(original_img, (0, 0), mask=mask_img)

                crop_img = masked_img.crop(crop_box)
                buf = io.BytesIO()
                crop_img.save(buf, format="JPEG", quality=95)
                crop_bytes = buf.getvalue()

                cand_obj = {
                    "crop_bytes": crop_bytes,
                    "category": category,
                    "crop_img": crop_img,
                    "label_raw": label_raw,
                    "score": score,
                    "area_ratio": area_ratio,
                }

                if label_raw in ("left-shoe", "right-shoe"):
                    shoes_crops.append(cand_obj)
                else:
                    candidates.append(cand_obj)
            except Exception as e:
                logger.warning("Error processing mask for %s: %s", label_raw, e)
                continue

        # Single-Item Photo Protection:
        # If any candidate covers >= 15% of the total image, filter out tiny noise fragments (< 5% area)
        has_major_garment = any(c["area_ratio"] >= 0.15 for c in candidates)
        if has_major_garment:
            candidates = [c for c in candidates if c["area_ratio"] >= 0.05]

        # Consolidate candidate crops by category (keep largest/highest scoring mask per category)
        category_map: dict[str, dict] = {}
        for c in candidates:
            cat = c["category"]
            if cat not in category_map or c["area_ratio"] > category_map[cat]["area_ratio"]:
                category_map[cat] = c

        detected_crops: list[tuple[bytes, str, Image.Image]] = [
            (obj["crop_bytes"], obj["category"], obj["crop_img"]) for obj in category_map.values()
        ]

        if shoes_crops:
            best_shoe = max(shoes_crops, key=lambda s: s["area_ratio"])
            detected_crops.append((best_shoe["crop_bytes"], "shoes", best_shoe["crop_img"]))

        # Fallback to full image if no valid candidates pass filters
        if not detected_crops:
            buf = io.BytesIO()
            original_img.save(buf, format="JPEG", quality=95)
            crop_bytes = buf.getvalue()
            detected_crops.append((crop_bytes, "top", original_img))

        results: list[SegmentAndEmbedResult] = []
        for crop_bytes, category, crop_img in detected_crops:
            color = _extract_dominant_color(crop_img)
            occasion_tags = _infer_occasion_tags(category, color)
            embedding = self._call_fashion_siglip_api(crop_bytes, crop_img)

            tags: GarmentTags = {
                "category": category,
                "occasion_tags": occasion_tags,
                "color": color,
            }

            results.append(
                SegmentAndEmbedResult(
                    crop=crop_bytes,
                    embedding=embedding,
                    tags=tags,
                )
            )

        return results
