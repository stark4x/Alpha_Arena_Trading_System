"""Base classes for LLM model clients"""

import asyncio
from abc import ABC, abstractmethod
from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)


class ModelClient(ABC):
    """Abstract base class for LLM clients"""

    def __init__(self, api_key: str, model_name: str):
        """
        Initialize model client.

        Args:
            api_key: API key for the provider
            model_name: Specific model name/version
        """
        self.api_key = api_key
        self.model_name = model_name

    @abstractmethod
    async def query(self, prompt: str, timeout: float = 15.0) -> str:
        """
        Query the model with a prompt.

        Args:
            prompt: Input prompt
            timeout: Timeout in seconds

        Returns:
            Model response text

        Raises:
            TimeoutError: If query exceeds timeout
            Exception: For other errors
        """
        pass


class ModelManager:
    """Manages multiple LLM clients and handles parallel queries"""

    def __init__(self):
        """Initialize model manager"""
        self.clients: Dict[str, ModelClient] = {}

    def register_client(self, agent_name: str, client: ModelClient) -> None:
        """
        Register a model client for an agent.

        Args:
            agent_name: Unique agent identifier
            client: Model client instance
        """
        self.clients[agent_name] = client
        logger.info(f"Registered client for agent: {agent_name}")

    async def query(
        self,
        agent_name: str,
        prompt: str,
        timeout: float = 15.0,
        retry: bool = True,
    ) -> Optional[str]:
        """
        Query a specific agent's model.

        Args:
            agent_name: Agent identifier
            prompt: Input prompt
            timeout: Timeout in seconds
            retry: Whether to retry once on failure

        Returns:
            Model response or None if failed
        """
        if agent_name not in self.clients:
            logger.error(f"No client registered for agent: {agent_name}")
            return None

        client = self.clients[agent_name]

        try:
            response = await client.query(prompt, timeout)
            return response
        except asyncio.TimeoutError:
            logger.warning(f"Timeout querying {agent_name}")
            if retry:
                logger.info(f"Retrying {agent_name}...")
                try:
                    response = await client.query(prompt, timeout)
                    return response
                except Exception as e:
                    logger.error(f"Retry failed for {agent_name}: {e}")
                    return None
            return None
        except Exception as e:
            logger.error(f"Error querying {agent_name}: {e}")
            if retry:
                logger.info(f"Retrying {agent_name}...")
                try:
                    response = await client.query(prompt, timeout)
                    return response
                except Exception as retry_e:
                    logger.error(f"Retry failed for {agent_name}: {retry_e}")
                    return None
            return None

    async def query_all(
        self,
        prompts: Dict[str, str],
        timeout: float = 15.0,
    ) -> Dict[str, Optional[str]]:
        """
        Query multiple agents in parallel.

        Args:
            prompts: Dict mapping agent_name to prompt
            timeout: Timeout per query

        Returns:
            Dict mapping agent_name to response (or None if failed)
        """
        tasks = {
            agent_name: self.query(agent_name, prompt, timeout)
            for agent_name, prompt in prompts.items()
        }

        results = await asyncio.gather(*tasks.values(), return_exceptions=True)

        return {
            agent_name: result if not isinstance(result, Exception) else None
            for agent_name, result in zip(tasks.keys(), results)
        }
