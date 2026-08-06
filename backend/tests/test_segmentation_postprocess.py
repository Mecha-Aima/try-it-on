"""Deterministic tests for SegFormer crop post-processing heuristics."""

from __future__ import annotations

import base64
import io
from unittest.mock import patch

from PIL import Image, ImageDraw

from app.ai.segmentation import RealSegmentationService


def _make_image(size: tuple[int, int], fill: tuple[int, int, int] = (245, 245, 245)) -> bytes:
    image = Image.new("RGB", size, fill)
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 120, size[0] - 80, size[1] - 120), fill=(90, 140, 200))
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _mask_for_box(size: tuple[int, int], box: tuple[int, int, int, int]) -> str:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rectangle(box, fill=255)
    buf = io.BytesIO()
    mask.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def _mask_for_boxes(size: tuple[int, int], boxes: list[tuple[int, int, int, int]]) -> str:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    for box in boxes:
        draw.rectangle(box, fill=255)
    buf = io.BytesIO()
    mask.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def test_single_item_detection_keeps_full_image():
    svc = RealSegmentationService()
    image_bytes = _make_image((600, 900))
    mask = _mask_for_box((600, 900), (180, 220, 420, 760))

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[{"label": "shirt", "score": 0.99, "mask": mask}],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    assert len(results) == 1
    crop_img = Image.open(io.BytesIO(results[0]["crop"]))
    assert crop_img.size == (600, 900)


def test_multi_item_detection_produces_separate_crops():
    svc = RealSegmentationService()
    image_bytes = _make_image((800, 1000))
    top_mask = _mask_for_box((800, 1000), (140, 120, 650, 380))
    bottom_mask = _mask_for_box((800, 1000), (170, 470, 630, 860))

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "shirt", "score": 0.98, "mask": top_mask},
            {"label": "trousers", "score": 0.97, "mask": bottom_mask},
        ],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    assert len(results) == 2
    crop_sizes = [Image.open(io.BytesIO(result["crop"])).size for result in results]

    assert crop_sizes[0] != (800, 1000)
    assert crop_sizes[1] != (800, 1000)
    assert crop_sizes[0] != crop_sizes[1]


def test_single_item_dress_label_is_refined_to_top():
    svc = RealSegmentationService()
    image_bytes = _make_image((600, 900))
    shirt_like_mask = _mask_for_box((600, 900), (120, 170, 480, 610))

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[{"label": "dress", "score": 0.98, "mask": shirt_like_mask}],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    assert len(results) == 1
    assert results[0]["tags"]["category"] == "top"
    crop_img = Image.open(io.BytesIO(results[0]["crop"]))
    assert crop_img.size == (600, 900)


def test_multi_item_same_category_keeps_both_items():
    svc = RealSegmentationService()
    image_bytes = _make_image((900, 900))
    left_top_mask = _mask_for_box((900, 900), (90, 140, 360, 620))
    right_top_mask = _mask_for_box((900, 900), (530, 160, 820, 640))

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "shirt", "score": 0.96, "mask": left_top_mask},
            {"label": "shirt", "score": 0.95, "mask": right_top_mask},
        ],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    assert len(results) == 2
    for result in results:
        crop_img = Image.open(io.BytesIO(result["crop"]))
        assert crop_img.size != (900, 900)


def test_single_mask_with_two_disconnected_items_splits_into_two_crops():
    svc = RealSegmentationService()
    image_bytes = _make_image((900, 900))
    combined_mask = _mask_for_boxes(
        (900, 900),
        [
            (90, 140, 360, 620),
            (530, 160, 820, 640),
        ],
    )

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "shirt", "score": 0.96, "mask": combined_mask},
        ],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    assert len(results) == 2
    for result in results:
        crop_img = Image.open(io.BytesIO(result["crop"]))
        assert crop_img.size != (900, 900)


def test_bottom_items_get_roomier_crop_padding():
    svc = RealSegmentationService()
    image_bytes = _make_image((800, 1000))
    bottom_mask = _mask_for_box((800, 1000), (210, 470, 590, 860))

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "trousers", "score": 0.97, "mask": bottom_mask},
        ],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    assert len(results) == 1
    crop_img = Image.open(io.BytesIO(results[0]["crop"]))
    assert crop_img.size == (800, 1000)

    category = "bottom"
    bbox = (210, 470, 591, 861)
    from app.ai.segmentation import _expand_bbox

    expanded = _expand_bbox(bbox, 800, 1000, category)
    expanded_width = expanded[2] - expanded[0]
    expanded_height = expanded[3] - expanded[1]

    assert expanded_width >= (bbox[2] - bbox[0]) * 1.5
    # Image-edge clamping limits the theoretical 1.75x expansion here.
    assert expanded_height >= (bbox[3] - bbox[1]) * 1.6


def test_multi_item_bottom_crop_keeps_context_below_incomplete_mask():
    svc = RealSegmentationService()
    image_bytes = _make_image((800, 1000))
    top_mask = _mask_for_box((800, 1000), (120, 100, 680, 350))
    # Reproduce a conservative pants mask that ends well before the image edge.
    bottom_mask = _mask_for_box((800, 1000), (260, 510, 540, 760))

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "shirt", "score": 0.98, "mask": top_mask},
            {"label": "pants", "score": 0.97, "mask": bottom_mask},
        ],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    bottom_result = next(result for result in results if result["tags"]["category"] == "bottom")
    bottom_crop = Image.open(io.BytesIO(bottom_result["crop"]))

    # Old padding produced a tight 394x357 crop for this mask.
    assert bottom_crop.width >= 448
    assert bottom_crop.height >= 560


def test_multi_item_bottom_crop_reaches_image_bottom_for_tall_pants():
    svc = RealSegmentationService()
    image_bytes = _make_image((768, 1024))
    top_mask = _mask_for_box((768, 1024), (120, 100, 650, 330))
    bottom_mask = _mask_for_box((768, 1024), (250, 470, 520, 790))

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "shirt", "score": 0.98, "mask": top_mask},
            {"label": "pants", "score": 0.97, "mask": bottom_mask},
        ],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    bottom_result = next(result for result in results if result["tags"]["category"] == "bottom")
    bottom_crop = Image.open(io.BytesIO(bottom_result["crop"]))

    assert bottom_crop.height >= 594
    assert bottom_crop.height <= 1024
    assert bottom_crop.width >= 384


def test_side_by_side_top_crop_does_not_include_bottom_garment():
    svc = RealSegmentationService()
    image_bytes = _make_image((800, 1000))
    top_mask = _mask_for_box((800, 1000), (30, 210, 430, 895))
    bottom_mask = _mask_for_box((800, 1000), (425, 220, 760, 980))

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "shirt", "score": 0.98, "mask": top_mask},
            {"label": "pants", "score": 0.97, "mask": bottom_mask},
        ],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    top_result = next(result for result in results if result["tags"]["category"] == "top")
    top_crop = Image.open(io.BytesIO(top_result["crop"]))

    assert top_crop.width <= 455
    assert top_crop.height < 1000


def test_bottom_crop_merges_pant_legs_separated_by_background_gap():
    svc = RealSegmentationService()
    image_bytes = _make_image((800, 1000))
    top_mask = _mask_for_box((800, 1000), (40, 210, 390, 880))
    bottom_mask = _mask_for_boxes(
        (800, 1000),
        [
            (450, 220, 560, 960),
            (650, 220, 760, 960),
        ],
    )

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "shirt", "score": 0.98, "mask": top_mask},
            {"label": "pants", "score": 0.97, "mask": bottom_mask},
        ],
    ), patch.object(svc, "_call_fashion_siglip_api", return_value=[0.1] * 768):
        results = svc.segment_and_embed(image_bytes)

    bottom_results = [result for result in results if result["tags"]["category"] == "bottom"]
    assert len(bottom_results) == 1

    bottom_crop = Image.open(io.BytesIO(bottom_results[0]["crop"]))
    assert bottom_crop.width >= 335
    assert bottom_crop.height >= 950


def test_object_detector_fallback_replaces_risky_side_by_side_boxes(monkeypatch):
    from app.ai import segmentation

    svc = RealSegmentationService()
    image_bytes = _make_image((800, 1000))
    # Reproduce a bad semantic top mask that bleeds across the full product set,
    # plus a too-narrow pants mask on only one leg.
    top_mask = _mask_for_box((800, 1000), (20, 200, 760, 960))
    bottom_mask = _mask_for_box((800, 1000), (620, 235, 735, 950))

    monkeypatch.setattr(segmentation.settings, "enable_object_detector", True)

    def fake_detector(_image: Image.Image) -> list[dict]:
        return [
            {"category": "top", "label_raw": "t-shirt", "score": 0.93, "bbox": (35, 215, 405, 910)},
            {"category": "bottom", "label_raw": "joggers", "score": 0.91, "bbox": (455, 220, 760, 965)},
        ]

    with patch.object(
        svc,
        "_call_segformer_api",
        return_value=[
            {"label": "shirt", "score": 0.98, "mask": top_mask},
            {"label": "pants", "score": 0.97, "mask": bottom_mask},
        ],
    ), patch.object(svc, "_call_object_detector", side_effect=fake_detector), patch.object(
        svc, "_call_fashion_siglip_api", return_value=[0.1] * 768
    ):
        results = svc.segment_and_embed(image_bytes)

    top_result = next(result for result in results if result["tags"]["category"] == "top")
    bottom_result = next(result for result in results if result["tags"]["category"] == "bottom")
    top_crop = Image.open(io.BytesIO(top_result["crop"]))
    bottom_crop = Image.open(io.BytesIO(bottom_result["crop"]))

    assert top_crop.width < 430
    assert bottom_crop.width >= 330
    assert bottom_crop.height >= 780
