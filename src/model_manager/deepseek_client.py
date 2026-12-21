# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""DeepSeek's OpenAI-compatible endpoint. Keep only the final answer."""

import asyncio
import os

from openai import AsyncOpenAI

from src.catalog import DEEPSEEK
from .base import InvalidReply, ModelClient


class DeepSeekClient(ModelClient):
    def __init__(self, api_key: str, model_name: str = DEEPSEEK, base_url: str | None = None):
        super().__init__(api_key, model_name)
        self.client = AsyncOpenAI(
            api_key=api_key,
            max_retries=0,
            base_url=base_url or os.getenv("DEEPSEEK_BASE_URL") or "https://api.deepseek.com",
        )

    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        async with asyncio.timeout(timeout):
            response = await self.client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": prompt}],
                reasoning_effort="low",
                max_tokens=8192,
                stream=False,
            )
        if not response.choices or response.choices[0].finish_reason != "stop":
            raise InvalidReply("DeepSeek response incomplete")
        return self.accept(response.choices[0].message.content)
