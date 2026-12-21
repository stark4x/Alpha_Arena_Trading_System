"""Anthropic (Claude) API client"""

import asyncio
from anthropic import AsyncAnthropic
from .base import ModelClient
import logging

logger = logging.getLogger(__name__)


class AnthropicClient(ModelClient):
    """Client for Anthropic Claude models"""

    def __init__(self, api_key: str, model_name: str = "claude-sonnet-4-5-20250929"):
        """
        Initialize Anthropic client.

        Args:
            api_key: Anthropic API key
            model_name: Model identifier (e.g., 'claude-sonnet-4-5-20250929')
        """
        super().__init__(api_key, model_name)
        self.client = AsyncAnthropic(api_key=api_key)

    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        """
        Query Anthropic model.

        Args:
            prompt: Input prompt
            timeout: Timeout in seconds

        Returns:
            Model response text
        """
        try:
            response = await asyncio.wait_for(
                self.client.messages.create(
                    model=self.model_name,
                    max_tokens=500,
                    temperature=0.7,
                    messages=[{"role": "user", "content": prompt}],
                ),
                timeout=timeout,
            )

            # Extract text from response
            content = response.content[0].text
            logger.debug(f"Anthropic response: {content[:100]}...")
            return content

        except asyncio.TimeoutError:
            logger.warning(f"Anthropic query timeout after {timeout}s")
            raise
        except Exception as e:
            logger.error(f"Anthropic query error: {e}")
            raise
