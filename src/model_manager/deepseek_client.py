"""DeepSeek API client (OpenAI-compatible)."""

import asyncio
import logging
import os

from openai import AsyncOpenAI

from .base import ModelClient

logger = logging.getLogger(__name__)


class DeepSeekClient(ModelClient):
    """Client for DeepSeek models."""

    def __init__(
        self,
        api_key: str,
        model_name: str = "deepseek-chat",
        base_url: str | None = None,
    ):
        """
        Initialize DeepSeek client.

        Args:
            api_key: DeepSeek API key.
            model_name: Model identifier (e.g., 'deepseek-chat', 'deepseek-reasoner').
            base_url: Optional override for API base URL. If not provided, will
                fall back to the DEEPSEEK_BASE_URL environment variable, then
                the default https://api.deepseek.com.
        """
        super().__init__(api_key, model_name)

        resolved_base_url = (
            base_url
            or os.getenv("DEEPSEEK_BASE_URL")
            or "https://api.deepseek.com"
        )

        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=resolved_base_url,
        )

    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        """
        Query DeepSeek model.

        Args:
            prompt: Input prompt.
            timeout: Timeout in seconds.

        Returns:
            Model response text.
        """
        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model_name,
                    messages=[{"role": "user", "content": prompt}],
                    stream=False,
                ),
                timeout=timeout,
            )

            content = response.choices[0].message.content
            if content is None:
                raise ValueError("Empty response from DeepSeek")

            logger.debug("DeepSeek response: %s", content[:100])
            return content

        except asyncio.TimeoutError:
            logger.warning("DeepSeek query timeout after %ss", timeout)
            raise
        except Exception as exc:
            logger.error("DeepSeek query error: %s", exc)
            raise
