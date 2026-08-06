"""Real prompt-enhancement service backed by a hosted VLM (Qwen2-VL-2B-Instruct).

Calls the Hugging Face Inference Providers chat-completion API with the raw user
message and expects a strict JSON contract back. Any transport failure or
malformed model output falls back to the keyword-matching stub so the chat
pipeline never hard-fails on a model outage.
"""

from __future__ import annotations

import json
import logging
import re

from huggingface_hub import InferenceClient

from app.ai.interfaces import EnhancedPrompt, PromptEnhancerService
from app.config import settings

logger = logging.getLogger(__name__)

_MODEL_ID = "Qwen/Qwen2-VL-2B-Instruct"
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
    """VLM-backed prompt enhancer with graceful degradation to the stub."""

    def __init__(self, model_id: str = _MODEL_ID) -> None:
        self._client = InferenceClient(token=settings.hf_token or None)
        self._model_id = model_id
        self._fallback: PromptEnhancerService | None = None

    def enhance_prompt(self, user_text: str) -> EnhancedPrompt:
        """Enhance *user_text* via the hosted VLM; fall back to the stub on failure.

        Returns:
            EnhancedPrompt with search_query, intent (full_outfit|anchor_match),
            and occasion constraints — always a valid contract shape.
        """
        try:
            response = self._client.chat_completion(
                model=self._model_id,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": user_text},
                ],
                max_tokens=200,
            )
            raw = response.choices[0].message.content or ""
            return _parse_vlm_output(raw, user_text)
        except Exception as exc:
            logger.warning("VLM enhance_prompt failed (%s); using stub fallback", exc)
            # Imported here to avoid a circular import: stubs.py builds this service.
            if self._fallback is None:
                from app.ai.stubs import StubPromptEnhancerService

                self._fallback = StubPromptEnhancerService()
            return self._fallback.enhance_prompt(user_text)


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
