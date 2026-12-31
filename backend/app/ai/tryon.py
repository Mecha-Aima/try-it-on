"""Real CatVTON-backed virtual try-on service."""

from __future__ import annotations

import base64
import io
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from PIL import Image

from app.ai.interfaces import TryOnService
from app.config import settings

_CATEGORY_TO_CLOTH_TYPE: dict[str, str] = {
    "top": "upper",
    "upper": "upper",
    "bottom": "lower",
    "lower": "lower",
    "dress": "overall",
    "overall": "overall",
}


class RealTryOnService(TryOnService):
    """Call CatVTON on Modal when CATVTON_MODAL_URL is set, otherwise the public Space via Gradio.

    Sends garment images with explicit `cloth_type` ('upper', 'lower', 'overall') to trigger
    CatVTON's internal AutoMasker. Multi-item outfits are applied sequentially. Unsupported
    categories (shoes, accessories) are filtered out automatically.
    """

    def __init__(self) -> None:
        self._client: Any | None = None

    def generate_tryon(
        self,
        avatar_image: bytes,
        outfit_images: list[bytes | tuple[bytes, str]],
    ) -> bytes:
        if not avatar_image:
            raise RuntimeError("CatVTON requires a non-empty avatar image")
        if not outfit_images:
            raise RuntimeError("CatVTON requires at least one garment image")

        items_to_apply: list[tuple[bytes, str]] = []
        has_dress = False
        for item in outfit_images:
            if isinstance(item, tuple):
                g_bytes, category = item
            else:
                g_bytes, category = item, "top"
            if not g_bytes:
                continue
            cloth_type = _CATEGORY_TO_CLOTH_TYPE.get((category or "").lower())
            if not cloth_type:
                continue

            if cloth_type == "overall":
                items_to_apply = [(g_bytes, cloth_type)]
                has_dress = True
                break
            elif not has_dress:
                items_to_apply.append((g_bytes, cloth_type))

        if not items_to_apply:
            return avatar_image

        current_person = avatar_image
        for garment_bytes, cloth_type in items_to_apply:
            current_person = self._generate_single_garment_tryon(
                person_image=current_person,
                garment_image=garment_bytes,
                cloth_type=cloth_type,
            )

        return current_person

    def _generate_single_garment_tryon(
        self,
        *,
        person_image: bytes,
        garment_image: bytes,
        cloth_type: str = "upper",
    ) -> bytes:
        if settings.catvton_modal_url:
            return self._modal_tryon(person_image, garment_image, cloth_type)
        try:
            client = self._get_client()
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as person_file, tempfile.NamedTemporaryFile(
                suffix=".png",
                delete=False,
            ) as garment_file, tempfile.NamedTemporaryFile(
                suffix=".png",
                delete=False,
            ) as mask_file:
                person_path = Path(person_file.name)
                garment_path = Path(garment_file.name)
                mask_path = Path(mask_file.name)

                person_file.write(person_image)
                garment_file.write(garment_image)

                try:
                    p_img = Image.open(io.BytesIO(person_image))
                    w, h = p_img.size
                except Exception:
                    w, h = 768, 1024
                transparent_mask = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                transparent_mask.save(mask_path, format="PNG")

            try:
                handle_file = self._get_handle_file()
                job = client.submit(
                    {
                        "background": handle_file(str(person_path)),
                        "layers": [handle_file(str(mask_path))],
                        "composite": None,
                    },
                    handle_file(str(garment_path)),
                    cloth_type,
                    settings.catvton_num_inference_steps,
                    settings.catvton_guidance_scale,
                    settings.catvton_seed,
                    "result only",
                    api_name=settings.catvton_api_name,
                )
                result = job.result(timeout=settings.catvton_timeout_seconds)
                return self._coerce_result_bytes(result)
            finally:
                person_path.unlink(missing_ok=True)
                garment_path.unlink(missing_ok=True)
                mask_path.unlink(missing_ok=True)
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning("CatVTON Space call failed: %s", exc)
            raise RuntimeError(f"CatVTON try-on generation failed: {exc}") from exc

    def _modal_tryon(self, person_image: bytes, garment_image: bytes, cloth_type: str) -> bytes:
        """Run one garment through the self-hosted CatVTON endpoint on Modal."""
        response = requests.post(
            settings.catvton_modal_url,
            json={
                "person": base64.b64encode(person_image).decode(),
                "garment": base64.b64encode(garment_image).decode(),
                "cloth_type": cloth_type,
                "steps": settings.catvton_num_inference_steps,
                "guidance": settings.catvton_guidance_scale,
                "seed": settings.catvton_seed,
            },
            headers={"Modal-Key": settings.modal_proxy_key, "Modal-Secret": settings.modal_proxy_secret},
            timeout=settings.catvton_timeout_seconds,
        )
        if not response.ok:
            raise RuntimeError(f"CatVTON Modal endpoint returned {response.status_code}: {response.text[:200]}")
        return response.content

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                from gradio_client import Client
            except ImportError as exc:
                raise RuntimeError("gradio_client is not installed for CatVTON integration") from exc

            try:
                self._client = Client(settings.catvton_space_id, hf_token=settings.hf_token or None)
            except Exception:
                self._client = Client("https://zhengchong-catvton.hf.space")
        return self._client

    @staticmethod
    def _get_handle_file():
        try:
            from gradio_client import handle_file
        except ImportError as exc:
            raise RuntimeError("gradio_client is not installed for CatVTON integration") from exc
        return handle_file

    def _coerce_result_bytes(self, result: Any) -> bytes:
        if isinstance(result, bytes):
            return result
        if isinstance(result, Image.Image):
            buffer = io.BytesIO()
            result.save(buffer, format="PNG")
            return buffer.getvalue()
        if isinstance(result, str):
            parsed = urlparse(result)
            if parsed.scheme in {"http", "https"}:
                response = requests.get(result, timeout=settings.catvton_timeout_seconds)
                response.raise_for_status()
                return response.content
            return Path(result).read_bytes()
        if isinstance(result, dict):
            for key in ("path", "url", "name"):
                value = result.get(key)
                if isinstance(value, str) and value:
                    return self._coerce_result_bytes(value)
        if isinstance(result, (list, tuple)) and result:
            return self._coerce_result_bytes(result[0])
        raise RuntimeError(f"Unsupported CatVTON result type: {type(result).__name__}")
