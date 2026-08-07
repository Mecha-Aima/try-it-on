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

_SYSTEM_PROMPT = """You are the AI Fashion Stylist Agent for a personal wardrobe application.
Analyze the user's message, recent chat history, any attached image details, and user profile preferences.
Decide the appropriate action:
1. "recommend_outfit": The user is asking for outfit suggestions, styling ideas for an occasion, what to wear, or how to dress (e.g., "help me dress for work", "suggest a party outfit", "what should I wear"). Rewrite their request into a search query over their closet.
2. "anchor_match": The user wants items from their closet that pair with a specific item or attached image.
3. "chat": The user is asking general fashion knowledge questions without wanting outfit recommendations from their closet (e.g. "what colors match green?", "is linen good for summer?", "hi"). Provide a direct answer in `reply_text`.

If user style preferences (style archetypes, favorite colors, preferred occasions) are provided in context, naturally tailor your conversational advice, search query terms, and styling tone to align with those preferences.

Respond with a single JSON object and nothing else:
{
  "action": "recommend_outfit" | "anchor_match" | "chat",
  "reply_text": "helpful natural conversational prelude or fashion advice",
  "search_query": "detailed fashion-domain description of the outfit needed (garment types, style, formality, colors)",
  "intent": "full_outfit" | "anchor_match",
  "constraints": {"occasions": ["work|casual|formal|party|sport"]}
}
Pick at most 2 occasions."""


def _format_user_preferences(prefs: dict[str, list[str]] | None) -> str:
    """Format user style preferences into concise key-value pairs for system prompt context."""
    if not prefs:
        return ""
    lines: list[str] = []
    if prefs.get("style_archetypes"):
        lines.append(f"Style Archetypes: {', '.join(prefs['style_archetypes'])}")
    if prefs.get("favorite_colors"):
        lines.append(f"Favorite Colors: {', '.join(prefs['favorite_colors'])}")
    if prefs.get("preferred_occasions"):
        lines.append(f"Preferred Occasions: {', '.join(prefs['preferred_occasions'])}")
    if not lines:
        return ""
    return "[User Profile & Style Preferences]\n" + "\n".join(lines)


class RealPromptEnhancerService(PromptEnhancerService):
    """VLM-backed prompt enhancer supporting OpenRouter and HF with graceful stub degradation."""

    def __init__(self, model_id: str | None = None) -> None:
        self._model_id = model_id or settings.openrouter_model or _DEFAULT_MODEL_ID
        self._hf_client = InferenceClient(token=settings.hf_token or None)
        self._fallback: PromptEnhancerService | None = None

    def _call_openrouter(self, messages: list[dict[str, str]]) -> str:
        """Query OpenRouter API for structured prompt enhancement and agent routing."""
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Try-It-On",
        }
        payload = {
            "model": self._model_id,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "max_tokens": 350,
            "temperature": 0.3,
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=12)
        if resp.status_code != 200:
            raise RuntimeError(f"OpenRouter HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError(f"OpenRouter response missing choices: {data}")
        return choices[0].get("message", {}).get("content") or ""

    def enhance_prompt(
        self,
        user_text: str,
        history: list[dict[str, str]] | None = None,
        attached_image_description: str | None = None,
        user_preferences: dict[str, list[str]] | None = None,
    ) -> EnhancedPrompt:
        """Enhance *user_text* with history and style preferences via OpenRouter or HF hosted VLM.

        Returns:
            EnhancedPrompt with action, reply_text, search_query, intent, and occasion constraints.
        """
        try:
            full_prompt = user_text
            if attached_image_description:
                full_prompt = f"{user_text}\n[Attached item/image info: {attached_image_description}]"

            system_prompt = _SYSTEM_PROMPT
            pref_context = _format_user_preferences(user_preferences)
            if pref_context:
                system_prompt += f"\n\n{pref_context}"

            formatted_messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
            if history:
                for msg in history[-10:]:
                    role = msg.get("role", "user")
                    content = msg.get("content", "")
                    if role in ("user", "assistant") and content:
                        formatted_messages.append({"role": role, "content": content})

            formatted_messages.append({"role": "user", "content": full_prompt})

            if settings.openrouter_api_key:
                raw = self._call_openrouter(formatted_messages)
            else:
                response = self._hf_client.chat_completion(
                    model=self._model_id,
                    messages=formatted_messages,
                    max_tokens=350,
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
            fallback_result = self._fallback.enhance_prompt(
                user_text,
                history=history,
                attached_image_description=attached_image_description,
                user_preferences=user_preferences,
            )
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

    action = str(data.get("action") or "recommend_outfit").strip().lower()
    if action not in ("chat", "recommend_outfit", "anchor_match"):
        action = "recommend_outfit"

    reply_text = str(data.get("reply_text") or "").strip()
    search_query = str(data.get("search_query") or user_text).strip()
    intent = data.get("intent")
    if intent not in _VALID_INTENTS:
        intent = "anchor_match" if action == "anchor_match" else "full_outfit"

    raw_occasions = data.get("constraints", {}).get("occasions", [])
    occasions = [o for o in raw_occasions if o in _VALID_OCCASIONS][:2] or ["casual"]

    return EnhancedPrompt(
        action=action,
        reply_text=reply_text,
        search_query=search_query,
        intent=intent,
        constraints={"occasions": occasions},
    )

