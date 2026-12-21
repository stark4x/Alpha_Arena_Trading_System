"""OpenAI API client"""

import asyncio
from openai import AsyncOpenAI
from .base import ModelClient
import logging

logger = logging.getLogger(__name__)


class OpenAIClient(ModelClient):
    """Client for OpenAI models (GPT-4, etc.)"""

    def __init__(self, api_key: str, model_name: str = "gpt-4o"):
        """
        Initialize OpenAI client.

        Args:
            api_key: OpenAI API key
            model_name: Model identifier (e.g., 'gpt-4o', 'gpt-4-turbo')
        """
        super().__init__(api_key, model_name)
        self.client = AsyncOpenAI(api_key=api_key)

    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        """
        Query OpenAI model.

        Args:
            prompt: Input prompt
            timeout: Timeout in seconds

        Returns:
            Model response text
        """
        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model_name,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.7,
                    max_tokens=500,
                ),
                timeout=timeout,
            )

            content = response.choices[0].message.content
            if content is None:
                raise ValueError("Empty response from OpenAI")

            logger.debug(f"OpenAI response: {content[:100]}...")
            return content

        except asyncio.TimeoutError:
            logger.warning(f"OpenAI query timeout after {timeout}s")
            raise
        except Exception as e:
            logger.error(f"OpenAI query error: {e}")
            raise
