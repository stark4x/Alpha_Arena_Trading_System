# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Claude Messages API with one bounded, explicit Fable → Opus fallback."""

import asyncio
import logging
import os

from anthropic import APIStatusError, AsyncAnthropic

from src.catalog import FABLE, OPUS
from .base import InvalidReply, ModelClient

logger = logging.getLogger(__name__)


def _can_fallback(exc: APIStatusError) -> bool:
    """Distinguish model availability from authentication, billing and safety errors."""
    error = exc.body if isinstance(exc.body, dict) else {}
    if isinstance(error.get("error"), dict):
        error = error["error"]
    message = str(error.get("message", "")).lower()
    kind = error.get("type")
    if any(w in message for w in ("billing", "credit", "payment", "safety", "policy", "refus")):
        return False
    if exc.status_code in (503, 529):
        return kind in ("overloaded_error", "service_unavailable_error", "api_error")
    if exc.status_code not in (403, 404) or kind not in ("permission_error", "not_found_error"):
        return False
    return FABLE in message or "model" in message


class AnthropicClient(ModelClient):
    def __init__(self, api_key: str, model_name: str = FABLE):
        super().__init__(api_key, model_name)
        self.client = AsyncAnthropic(api_key=api_key, max_retries=0)
        self.allow_fallback = model_name == FABLE and os.getenv(
            "ANTHROPIC_FALLBACK", ""
        ).strip().lower() not in {"0", "off", "false"}
        self.retry_transient = not self.allow_fallback

    async def _message(self, model: str, prompt: str) -> str:
        options = {"output_config": {"effort": "low"}} if model in {FABLE, OPUS} else {}
        result = await self.client.messages.create(
            model=model,
            max_tokens=8192,
            messages=[{"role": "user", "content": prompt}],
            **options,
        )
        if result.stop_reason != "end_turn":
            raise InvalidReply("Claude response incomplete or refused")
        text = "".join(block.text for block in result.content if block.type == "text")
        return self.accept(text, model)

    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        # Both requests share the same deadline. Attempt Fable again on the next tick.
        async with asyncio.timeout(timeout):
            try:
                return await self._message(self.model_name, prompt)
            except APIStatusError as exc:
                if not self.allow_fallback or not _can_fallback(exc):
                    raise
                logger.warning("Claude Fable unavailable (HTTP %d). Trying Opus.", exc.status_code)
            return await self._message(OPUS, prompt)
