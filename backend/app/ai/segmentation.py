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
from collections import deque

import requests
from PIL import Image, ImageFilter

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
_object_detector_pipeline = None

_DETECTOR_LABEL_TO_CATEGORY: dict[str, str] = {
    "shirt": "top",
    "t-shirt": "top",
    "tee shirt": "top",
    "top": "top",
    "blouse": "top",
    "sweater": "top",
    "jacket": "top",
    "coat": "top",
    "pants": "bottom",
    "trousers": "bottom",
    "joggers": "bottom",
    "sweatpants": "bottom",
    "jeans": "bottom",
    "shorts": "bottom",
    "skirt": "bottom",
    "shoes": "shoes",
    "shoe": "shoes",
}

_DETECTOR_PROMPTS = list(_DETECTOR_LABEL_TO_CATEGORY.keys())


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


def _get_object_detector():
    """Lazy-load the optional zero-shot object detector."""
    global _object_detector_pipeline
    if _object_detector_pipeline is None:
        try:
            from transformers import pipeline

            _object_detector_pipeline = pipeline(
                task="zero-shot-object-detection",
                model=settings.object_detector_model,
            )
            logger.info("Loaded object detector: %s", settings.object_detector_model)
        except Exception as e:
            logger.warning("Object detector unavailable: %s", e)
            return None
    return _object_detector_pipeline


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


def _threshold_mask(mask_img: Image.Image) -> Image.Image:
    """Convert a SegFormer mask image into a binary mask."""
    binary = mask_img.convert("L")
    return binary.point(lambda p: 255 if p > 0 else 0, mode="L")


def _component_bboxes(mask_img: Image.Image) -> list[tuple[tuple[int, int, int, int], int]]:
    """Return bounding boxes for every connected component in a binary mask."""
    binary = _threshold_mask(mask_img)
    w, h = binary.size
    pixels = binary.load()
    visited = bytearray(w * h)
    components: list[tuple[tuple[int, int, int, int], int]] = []

    for y in range(h):
        row_offset = y * w
        for x in range(w):
            idx = row_offset + x
            if visited[idx] or pixels[x, y] == 0:
                continue

            queue: deque[tuple[int, int]] = deque([(x, y)])
            visited[idx] = 1
            min_x = max_x = x
            min_y = max_y = y
            area = 0

            while queue:
                cx, cy = queue.popleft()
                area += 1

                if cx < min_x:
                    min_x = cx
                if cx > max_x:
                    max_x = cx
                if cy < min_y:
                    min_y = cy
                if cy > max_y:
                    max_y = cy

                for nx, ny in (
                    (cx - 1, cy),
                    (cx + 1, cy),
                    (cx, cy - 1),
                    (cx, cy + 1),
                ):
                    if 0 <= nx < w and 0 <= ny < h:
                        nidx = ny * w + nx
                        if not visited[nidx] and pixels[nx, ny] != 0:
                            visited[nidx] = 1
                            queue.append((nx, ny))

            components.append(((min_x, min_y, max_x + 1, max_y + 1), area))

    components.sort(key=lambda component: component[1], reverse=True)
    return components


def _mask_bbox_and_area(mask_img: Image.Image) -> tuple[tuple[int, int, int, int], int] | None:
    """Return the full foreground bbox and pixel area for a binary-ish mask."""
    binary = _threshold_mask(mask_img)
    bbox = binary.getbbox()
    if not bbox:
        return None
    foreground_count = binary.histogram()[255]
    return bbox, foreground_count


def _expand_bbox(
    bbox: tuple[int, int, int, int],
    orig_w: int,
    orig_h: int,
    category: str,
) -> tuple[int, int, int, int]:
    """Pad a mask bbox proportionally so we do not cut off garment edges."""
    left, top, right, bottom = bbox
    bw = max(1, right - left)
    bh = max(1, bottom - top)

    if category == "bottom":
        # Bottom masks are often the least trustworthy near the hem, so anchor
        # the crop to the lower part of the original image instead of trusting
        # the mask's bottom edge alone.
        pad_left = pad_right = max(24, int(round(bw * 0.35)))
        pad_top = max(28, int(round(bh * 0.38)))
        crop_left = max(0, left - pad_left)
        crop_right = min(orig_w, right + pad_right)
        crop_top = max(0, top - pad_top)
        crop_bottom = orig_h

        min_target_height = max(
            int(round(orig_h * 0.58)),
            int(round(bh * 1.9)),
        )
        if crop_bottom - crop_top < min_target_height:
            crop_top = max(0, crop_bottom - min_target_height)

        min_target_width = max(
            int(round(bw * 1.7)),
            int(round(orig_w * 0.5)),
        )
        current_width = crop_right - crop_left
        if current_width < min_target_width:
            deficit = min_target_width - current_width
            extra_left = deficit // 2
            extra_right = deficit - extra_left
            crop_left = max(0, crop_left - extra_left)
            crop_right = min(orig_w, crop_right + extra_right)

            current_width = crop_right - crop_left
            if current_width < min_target_width:
                if crop_left == 0:
                    crop_right = min(orig_w, crop_left + min_target_width)
                elif crop_right == orig_w:
                    crop_left = max(0, crop_right - min_target_width)

        return (crop_left, crop_top, crop_right, crop_bottom)
    elif category == "dress":
        pad_left = pad_right = max(10, int(round(bw * 0.18)))
        pad_top = pad_bottom = max(12, int(round(bh * 0.18)))
    else:
        pad_left = pad_right = max(8, int(round(bw * 0.15)))
        pad_top = pad_bottom = max(8, int(round(bh * 0.15)))

    return (
        max(0, left - pad_left),
        max(0, top - pad_top),
        min(orig_w, right + pad_right),
        min(orig_h, bottom + pad_bottom),
    )


def _pad_detector_bbox(
    bbox: tuple[int, int, int, int],
    orig_w: int,
    orig_h: int,
) -> tuple[int, int, int, int]:
    """Lightly pad an object-detector box without changing its layout anchor."""
    left, top, right, bottom = bbox
    bw = max(1, right - left)
    bh = max(1, bottom - top)
    pad_x = max(8, int(round(bw * 0.06)))
    pad_y = max(8, int(round(bh * 0.06)))
    return (
        max(0, left - pad_x),
        max(0, top - pad_y),
        min(orig_w, right + pad_x),
        min(orig_h, bottom + pad_y),
    )


def _side_by_side_layout(box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]) -> bool:
    """Return true when two boxes look horizontally adjacent, not stacked."""
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    overlap_y = max(0, min(ay2, by2) - max(ay1, by1))
    min_height = max(1, min(ay2 - ay1, by2 - by1))
    overlap_x = max(0, min(ax2, bx2) - max(ax1, bx1))
    min_width = max(1, min(ax2 - ax1, bx2 - bx1))
    return overlap_y / min_height >= 0.25 and overlap_x / min_width < 0.35


def _needs_object_detector_fallback(candidates: list[dict], orig_w: int, orig_h: int) -> bool:
    """Detect layouts where human-parsing masks are likely unreliable."""
    tops = [c for c in candidates if c["category"] == "top"]
    bottoms = [c for c in candidates if c["category"] == "bottom"]
    if not tops or not bottoms:
        return False

    for top in tops:
        for bottom in bottoms:
            if _side_by_side_layout(top["bbox"], bottom["bbox"]):
                return True

            bottom_left, _bottom_top, bottom_right, bottom_bottom = bottom["bbox"]
            bottom_w = max(1, bottom_right - bottom_left)
            bottom_h = max(1, bottom_bottom - bottom["bbox"][1])
            if bottom_h / bottom_w >= 2.6 and bottom_w / max(1, orig_w) < 0.32:
                return True

            if _bbox_iou(top["crop_box"], bottom["bbox"]) > 0.08:
                return True

    return False


def _detector_category(label: str) -> str | None:
    normalized = label.lower().strip()
    return _DETECTOR_LABEL_TO_CATEGORY.get(normalized)


def _clip_crop_away_from_related_items(
    crop_box: tuple[int, int, int, int],
    candidate: dict,
    related_candidates: list[dict],
    orig_w: int,
) -> tuple[int, int, int, int]:
    """Trim crop bleed between side-by-side garments with different categories."""
    if candidate["category"] not in ("top", "bottom"):
        return crop_box

    left, top, right, bottom = crop_box
    cand_left, cand_top, cand_right, cand_bottom = candidate["bbox"]
    cand_center_x = (cand_left + cand_right) / 2.0
    cand_height = max(1, cand_bottom - cand_top)
    margin = max(8, int(round(orig_w * 0.015)))

    for other in related_candidates:
        if other is candidate or other["category"] == candidate["category"]:
            continue
        if {candidate["category"], other["category"]} != {"top", "bottom"}:
            continue

        other_left, other_top, other_right, other_bottom = other["bbox"]
        vertical_overlap = min(cand_bottom, other_bottom) - max(cand_top, other_top)
        if vertical_overlap <= cand_height * 0.25:
            continue

        other_center_x = (other_left + other_right) / 2.0
        if other_center_x > cand_center_x and right > other_left:
            right = min(right, max(cand_right + margin, other_left - margin))
        elif other_center_x < cand_center_x and left < other_right:
            left = max(left, min(cand_left - margin, other_right + margin))

    if right <= left:
        return crop_box
    return (max(0, left), top, min(orig_w, right), bottom)


def _bbox_iou(box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]) -> float:
    """Compute IoU for two bounding boxes."""
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b

    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)

    if inter_x2 <= inter_x1 or inter_y2 <= inter_y1:
        return 0.0

    inter_area = float(inter_x2 - inter_x1) * float(inter_y2 - inter_y1)
    area_a = float(max(1, ax2 - ax1) * max(1, ay2 - ay1))
    area_b = float(max(1, bx2 - bx1) * max(1, by2 - by1))
    return inter_area / max(1.0, area_a + area_b - inter_area)


def _refine_category(
    label_raw: str,
    bbox: tuple[int, int, int, int],
    orig_w: int,
    orig_h: int,
) -> str | None:
    """Map the raw SegFormer label to an app category."""
    return _LABEL_TO_CATEGORY.get(label_raw)


def _refine_single_item_category(
    category: str,
    bbox: tuple[int, int, int, int],
    orig_w: int,
    orig_h: int,
) -> str:
    """Correct obvious single-item mislabels without affecting multi-item flat-lays."""
    left, top, right, bottom = bbox
    bw = max(1, right - left)
    bh = max(1, bottom - top)
    aspect = float(bw) / float(bh)
    vertical_coverage = float(bh) / float(orig_h) if orig_h > 0 else 0.0

    if category == "dress" and (aspect >= 0.72 or vertical_coverage < 0.62):
        return "top"

    return category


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

    def _call_object_detector(self, image: Image.Image) -> list[dict]:
        """Return object-level garment boxes from the optional detector."""
        if not settings.enable_object_detector:
            return []

        detector = _get_object_detector()
        if detector is None:
            return []

        try:
            raw_results = detector(
                image,
                candidate_labels=_DETECTOR_PROMPTS,
                threshold=settings.object_detector_threshold,
            )
        except TypeError:
            # Older transformers versions use `candidate_labels` but some
            # pipelines accept the labels as the second positional argument.
            raw_results = detector(image, _DETECTOR_PROMPTS, threshold=settings.object_detector_threshold)
        except Exception as e:
            logger.warning("Object detector call failed: %s", e)
            return []

        detections: list[dict] = []
        for result in raw_results if isinstance(raw_results, list) else []:
            label = str(result.get("label", "")).lower()
            category = _detector_category(label)
            box = result.get("box") or {}
            if not category or not isinstance(box, dict):
                continue

            try:
                bbox = (
                    int(round(float(box["xmin"]))),
                    int(round(float(box["ymin"]))),
                    int(round(float(box["xmax"]))),
                    int(round(float(box["ymax"]))),
                )
            except (KeyError, TypeError, ValueError):
                continue

            left, top, right, bottom = bbox
            if right <= left or bottom <= top:
                continue

            detections.append(
                {
                    "category": category,
                    "label_raw": label,
                    "score": float(result.get("score", 0.0)),
                    "bbox": bbox,
                }
            )

        return detections

    def _detector_fallback_candidates(
        self,
        image: Image.Image,
        existing_candidates: list[dict],
        orig_w: int,
        orig_h: int,
    ) -> list[dict]:
        """Use detector boxes for risky product layouts when available."""
        detections = self._call_object_detector(image)
        if not detections:
            return existing_candidates

        best_by_category: dict[str, dict] = {}
        for detection in sorted(detections, key=lambda d: d["score"], reverse=True):
            category = detection["category"]
            if category not in ("top", "bottom", "shoes"):
                continue
            if category in best_by_category:
                continue

            left, top, right, bottom = detection["bbox"]
            bw = right - left
            bh = bottom - top
            area_ratio = float(bw * bh) / float(orig_w * orig_h)
            if area_ratio < 0.035:
                continue

            best_by_category[category] = {
                "category": category,
                "label_raw": detection["label_raw"],
                "score": detection["score"],
                "area_ratio": area_ratio,
                "component_ratio": area_ratio,
                "bbox": detection["bbox"],
                "crop_box": _pad_detector_bbox(detection["bbox"], orig_w, orig_h),
                "source": "object_detector",
            }

        if not {"top", "bottom"}.issubset(best_by_category):
            return existing_candidates

        categories_to_replace = set(best_by_category)
        preserved = [c for c in existing_candidates if c["category"] not in categories_to_replace]
        detector_candidates = [best_by_category[category] for category in ("top", "bottom", "shoes") if category in best_by_category]
        return [*detector_candidates, *preserved]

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

            # 1. Score threshold check (ignore low-confidence detections < 0.50)
            score = float(item.get("score", 1.0))
            if score < 0.50:
                continue

            label_raw = str(item.get("label", "")).lower()
            if label_raw in _IGNORED_LABELS or not item.get("mask"):
                continue

            try:
                mask_bytes = base64.b64decode(item["mask"])
                mask_img = Image.open(io.BytesIO(mask_bytes)).convert("L")

                if mask_img.size != (orig_w, orig_h):
                    mask_img = mask_img.resize((orig_w, orig_h), Image.Resampling.NEAREST)

                # Clean up the mask a bit before extracting the crop. This helps
                # when SegFormer returns fragmented blobs or a mask that stops at
                # the garment interior instead of the outer silhouette.
                mask_img = mask_img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))

                category_for_mask = _refine_category(label_raw, (0, 0, orig_w, orig_h), orig_w, orig_h)
                if not category_for_mask:
                    continue

                if category_for_mask == "bottom":
                    # Pants/joggers often have a visible background gap between
                    # legs. Keep the full mask bbox so that gap does not split
                    # the garment into narrow leg crops.
                    full_mask_component = _mask_bbox_and_area(mask_img)
                    components = [full_mask_component] if full_mask_component else []
                else:
                    components = _component_bboxes(mask_img)

                if not components:
                    continue

                for bbox, component_area in components:
                    category = _refine_category(label_raw, bbox, orig_w, orig_h)
                    if not category:
                        continue

                    left, top, right, bottom = bbox
                    bw = right - left
                    bh = bottom - top
                    area_ratio = float(bw * bh) / float(orig_w * orig_h)
                    component_ratio = float(component_area) / float(orig_w * orig_h)

                    # Ignore tiny disconnected fragments from semantic masks.
                    if area_ratio < 0.04 or component_ratio < 0.015:
                        continue

                    cand_obj = {
                        "category": category,
                        "label_raw": label_raw,
                        "score": score,
                        "area_ratio": area_ratio,
                        "component_ratio": component_ratio,
                        "bbox": bbox,
                        "crop_box": _expand_bbox((left, top, right, bottom), orig_w, orig_h, category),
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
            candidates = [c for c in candidates if c["area_ratio"] >= 0.05 and c["component_ratio"] >= 0.02]

        # Keep spatially distinct garments even if they share the same category.
        distinct_candidates: list[dict] = []
        for candidate in sorted(candidates, key=lambda c: (c["score"], c["area_ratio"]), reverse=True):
            if any(_bbox_iou(candidate["bbox"], kept["bbox"]) >= 0.55 for kept in distinct_candidates):
                continue
            distinct_candidates.append(candidate)

        if _needs_object_detector_fallback(distinct_candidates, orig_w, orig_h):
            distinct_candidates = self._detector_fallback_candidates(
                original_img,
                distinct_candidates,
                orig_w,
                orig_h,
            )

        def build_crop(candidate: dict, related_candidates: list[dict]) -> tuple[bytes, str, Image.Image]:
            crop_box = _clip_crop_away_from_related_items(
                candidate["crop_box"],
                candidate,
                related_candidates,
                orig_w,
            )
            crop_img = original_img.crop(crop_box)
            buf = io.BytesIO()
            crop_img.save(buf, format="JPEG", quality=95)
            return buf.getvalue(), candidate["category"], crop_img

        detected_crops: list[tuple[bytes, str, Image.Image]] = [
            build_crop(obj, distinct_candidates) for obj in distinct_candidates
        ]

        if shoes_crops:
            best_shoe = max(shoes_crops, key=lambda s: s["area_ratio"])
            detected_crops.append(build_crop(best_shoe, distinct_candidates))

        # Single-item photos should not be forced into a cropped preview. If only
        # one garment is detected, keep the full image so we do not chop the item.
        if len(detected_crops) == 1 and len(distinct_candidates) == 1 and not shoes_crops:
            refined_category = _refine_single_item_category(
                distinct_candidates[0]["category"],
                distinct_candidates[0]["bbox"],
                orig_w,
                orig_h,
            )
            distinct_candidates[0]["category"] = refined_category
            full_buf = io.BytesIO()
            original_img.save(full_buf, format="JPEG", quality=95)
            full_bytes = full_buf.getvalue()
            only_category = refined_category
            detected_crops[0] = (full_bytes, only_category, original_img)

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
