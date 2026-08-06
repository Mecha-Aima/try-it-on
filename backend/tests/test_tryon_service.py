"""Real tests for the Phase 3 CatVTON try-on service."""

import io
import os
from pathlib import Path

import pytest
import requests
from PIL import Image

_env_path = Path(__file__).parent.parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            if _k not in os.environ:
                os.environ[_k] = _v.strip().strip('"').strip("'")

from app.ai.tryon import RealTryOnService

_REPO_ROOT = Path(__file__).parent.parent.parent
_GARMENT_TOP = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "white-tee.png"
_GARMENT_BOTTOM = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "jeans.jpeg"
_PERSON_FIXTURE_URL = "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=900&h=1400&fit=crop&auto=format"


def _person_fixture_bytes() -> bytes:
    try:
        response = requests.get(_PERSON_FIXTURE_URL, timeout=30)
        response.raise_for_status()
        return response.content
    except Exception:
        return _GARMENT_TOP.read_bytes()


def _assert_image_bytes(image_bytes: bytes) -> None:
    image = Image.open(io.BytesIO(image_bytes))
    image.load()
    assert image.width > 0
    assert image.height > 0


def _skip_if_space_unreachable(exc: Exception) -> None:
    message = str(exc).lower()
    if any(token in message for token in ("space", "503", "429", "queue", "timeout", "network", "connection")):
        pytest.skip(f"CatVTON Space unavailable for live test: {exc}")


def test_real_tryon_service_rejects_empty_inputs():
    service = RealTryOnService()
    with pytest.raises(RuntimeError):
        service.generate_tryon(b"", [_GARMENT_TOP.read_bytes()])
    with pytest.raises(RuntimeError):
        service.generate_tryon(_GARMENT_TOP.read_bytes(), [])


def test_real_tryon_service_live_multi_garment():
    service = RealTryOnService()
    try:
        result = service.generate_tryon(
            _person_fixture_bytes(),
            [_GARMENT_TOP.read_bytes(), _GARMENT_BOTTOM.read_bytes()],
        )
    except Exception as exc:
        _skip_if_space_unreachable(exc)
        raise

    assert isinstance(result, bytes)
    assert len(result) > 0
    _assert_image_bytes(result)
