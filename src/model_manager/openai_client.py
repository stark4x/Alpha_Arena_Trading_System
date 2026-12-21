# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Stateless OpenAI Responses API adapter."""

import asyncio

from openai import AsyncOpenAI

from src.catalog import OPENAI
from .base import InvalidReply, ModelClient


class OpenAIClient(ModelClient):
    def __init__(self, api_key: str, model_name: str = OPENAI):
        super().__init__(api_key, model_name)
        self.client = AsyncOpenAI(api_key=api_key, max_retries=0)

    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        options = {}
        if self.model_name.startswith(("gpt-6", "gpt-5", "o3", "o4")):
            options["reasoning"] = {"effort": "low"}
        async with asyncio.timeout(timeout):
            response = await self.client.responses.create(
                model=self.model_name, input=prompt, max_output_tokens=8192, store=False, **options
            )
        if response.status != "completed" or any(
            part.type == "refusal"
            for item in response.output
            if item.type == "message"
            for part in item.content
        ):
            raise InvalidReply("OpenAI response incomplete or refused")
        return self.accept(response.output_text)
