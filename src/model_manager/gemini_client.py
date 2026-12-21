# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Native asynchronous Google Gen AI client with credentials scoped per agent."""

import asyncio

from google import genai
from google.genai import types

from src.catalog import GEMINI
from .base import InvalidReply, ModelClient


class GeminiClient(ModelClient):
    def __init__(self, api_key: str, model_name: str = GEMINI):
        super().__init__(api_key, model_name)
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
        )

    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        config = types.GenerateContentConfig(max_output_tokens=32768)
        if self.model_name.startswith(("gemini-4-", "gemini-3-")):
            config.thinking_config = types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
        async with asyncio.timeout(timeout):
            reply = await self.client.aio.models.generate_content(
                model=self.model_name, contents=prompt, config=config
            )
        if not reply.candidates or reply.candidates[0].finish_reason != types.FinishReason.STOP:
            raise InvalidReply("Gemini response blocked or incomplete")
        return self.accept(reply.text)
