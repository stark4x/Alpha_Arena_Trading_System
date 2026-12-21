# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Asynchronous model adapters. Never log prompts, tokens or provider error bodies."""

import asyncio
import logging
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


class InvalidReply(ValueError):
    """A partial, refused or empty completion must not reach an order parser."""


class ModelClient(ABC):
    # Clients that already manage a fallback within their timeout own all retries.
    retry_transient = True

    def __init__(self, api_key: str, model_name: str):
        self.model_name = model_name
        self.last_model: str | None = None

    def accept(self, text: str | None, model: str | None = None) -> str:
        if not text or not text.strip():
            raise InvalidReply("No final text")
        self.last_model = model or self.model_name
        return text.strip()

    @abstractmethod
    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        """Return only a finished, visible model response."""


class ModelManager:
    def __init__(self):
        self.clients: dict[str, ModelClient] = {}

    def register_client(self, agent_name: str, client: ModelClient) -> None:
        self.clients[agent_name] = client

    async def query(
        self, agent_name: str, prompt: str, timeout: float = 15.0, retry: bool = True
    ) -> str | None:
        client = self.clients.get(agent_name)
        if not client:
            logger.error("No client registered for %s", agent_name)
            return None
        retry = retry and client.retry_transient
        for attempt in range(2 if retry else 1):
            try:
                return await client.query(prompt, timeout)
            except Exception as exc:
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                logger.warning("Model call failed for %s (%s)", agent_name, type(exc).__name__)
                if isinstance(exc, InvalidReply) or (
                    isinstance(status, int) and 400 <= status < 500
                ):
                    return None
                if retry and attempt == 0:
                    logger.info("Retrying %s once", agent_name)
        return None

    async def query_all(
        self, prompts: dict[str, str], timeout: float = 15.0
    ) -> dict[str, str | None]:
        results = await asyncio.gather(
            *(self.query(name, prompt, timeout) for name, prompt in prompts.items())
        )
        return dict(zip(prompts, results))
