"""Real prompt-enhancement service backed by OpenRouter / Hugging Face hosted VLM.

Calls OpenRouter (or Hugging Face Inference Providers) chat-completion API with the raw
user message and expects a strict JSON contract back. Any transport failure, quota limit,
or malformed model output falls back to the keyword-matching stub so the chat pipeline
never hard-fails on a model outage.
"""

from __future__ import annotations

import json
import logging
import re
import requests

from huggingface_hub import InferenceClient

from app.ai.interfaces import EnhancedPrompt, PromptEnhancerService
from app.config import settings

logger = logging.getLogger(__name__)

_DEFAULT_MODEL_ID = "qwen/qwen-2.5-7b-instruct"
_VALID_OCCASIONS = {"work", "casual", "formal", "party", "sport"}
_VALID_INTENTS = {"full_outfit", "anchor_match"}

_SYSTEM_PROMPT = """You are the query planner for a fashion wardrobe search engine.
Rewrite the user's styling request into a search query over THEIR OWN closet.
Respond with a single JSON object and nothing else:
{
  "search_query": "detailed fashion-domain description of the outfit needed (garment types, style, formality, colors)",
  "intent": "full_outfit" or "anchor_match",
  "constraints": {"occasions": ["work|casual|formal|party|sport"]}
}
Use intent "anchor_match" only when the user wants items to pair with one specific
item they already own. Pick at most 2 occasions. Do not invent items they must buy."""


class RealPromptEnhancerService(PromptEnhancerService):
    """VLM-backed prompt enhancer supporting OpenRouter and HF with graceful stub degradation."""

    def __init__(self, model_id: str | None = None) -> None:
        self._model_id = model_id or settings.openrouter_model or _DEFAULT_MODEL_ID
        self._hf_client = InferenceClient(token=settings.hf_token or None)
        self._fallback: PromptEnhancerService | None = None

    def _call_openrouter(self, user_text: str) -> str:
        """Query OpenRouter API for structured prompt enhancement."""
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Try-It-On",
        }
        payload = {
            "model": self._model_id,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_text},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": 200,
            "temperature": 0.2,
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=12)
        if resp.status_code != 200:
            raise RuntimeError(f"OpenRouter HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError(f"OpenRouter response missing choices: {data}")
        return choices[0].get("message", {}).get("content") or ""

    def enhance_prompt(self, user_text: str) -> EnhancedPrompt:
        """Enhance *user_text* via OpenRouter or HF hosted VLM; fall back to stub on failure.

        Returns:
            EnhancedPrompt with search_query, intent (full_outfit|anchor_match),
            and occasion constraints — always a valid contract shape.
        """
        try:
            if settings.openrouter_api_key:
                raw = self._call_openrouter(user_text)
            else:
                response = self._hf_client.chat_completion(
                    model=self._model_id,
                    messages=[
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user", "content": user_text},
                    ],
                    max_tokens=200,
                )
                raw = response.choices[0].message.content or ""

            logger.info("VLM raw output: %r", raw)
            enhanced = _parse_vlm_output(raw, user_text)
            logger.info("VLM enhanced prompt: %s", enhanced)
            return enhanced
        except Exception as exc:
            logger.warning("VLM enhance_prompt failed (%s: %s); using stub fallback", type(exc).__name__, exc)
            if self._fallback is None:
                from app.ai.stubs import StubPromptEnhancerService

                self._fallback = StubPromptEnhancerService()
            fallback_result = self._fallback.enhance_prompt(user_text)
            logger.info("Stub fallback enhanced prompt: %s", fallback_result)
            return fallback_result


def _parse_vlm_output(raw: str, user_text: str) -> EnhancedPrompt:
    """Extract and validate the JSON contract from raw VLM output.

    Raises:
        ValueError: If no usable JSON object is found — triggers stub fallback.
    """
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError(f"VLM returned no JSON object: {raw[:120]!r}")

    data = json.loads(match.group(0))

    search_query = str(data.get("search_query") or user_text).strip()
    intent = data.get("intent")
    if intent not in _VALID_INTENTS:
        intent = "full_outfit"

    raw_occasions = data.get("constraints", {}).get("occasions", [])
    occasions = [o for o in raw_occasions if o in _VALID_OCCASIONS][:2] or ["casual"]

    return EnhancedPrompt(
        search_query=search_query,
        intent=intent,
        constraints={"occasions": occasions},
    )
