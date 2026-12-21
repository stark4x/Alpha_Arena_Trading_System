"""Google Gemini API client"""

import asyncio
import google.generativeai as genai
from .base import ModelClient
import logging

logger = logging.getLogger(__name__)


class GeminiClient(ModelClient):
    """Client for Google Gemini models"""

    def __init__(self, api_key: str, model_name: str = "gemini-pro"):
        """
        Initialize Gemini client.

        Args:
            api_key: Google API key
            model_name: Model identifier (e.g., 'gemini-pro')
        """
        super().__init__(api_key, model_name)
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel(model_name)

    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        """
        Query Gemini model.

        Args:
            prompt: Input prompt
            timeout: Timeout in seconds

        Returns:
            Model response text
        """
        try:
            # Gemini SDK doesn't have native async, so we run in executor
            loop = asyncio.get_event_loop()
            response = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    lambda: self.model.generate_content(
                        prompt,
                        generation_config=genai.types.GenerationConfig(
                            temperature=0.7,
                            max_output_tokens=500,
                        ),
                    ),
                ),
                timeout=timeout,
            )

            content = response.text
            logger.debug(f"Gemini response: {content[:100]}...")
            return content

        except asyncio.TimeoutError:
            logger.warning(f"Gemini query timeout after {timeout}s")
            raise
        except Exception as e:
            logger.error(f"Gemini query error: {e}")
            raise
