"""OpenAI-compatible LLM client for conversation analysis."""
import httpx
import json
import logging
from typing import Any

from src.config import settings

logger = logging.getLogger(__name__)


class LLMClient:
    """Thin wrapper around any OpenAI-compatible chat API."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
    ):
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.api_key = api_key or settings.llm_api_key
        self.model = model or settings.llm_model

    async def chat(
        self, messages: list[dict], temperature: float = 0.3, response_format: dict | None = None
    ) -> dict[str, Any]:
        """Send a chat completion request. Returns parsed JSON if response_format is json_object."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if response_format:
            payload["response_format"] = response_format

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        content = data["choices"][0]["message"]["content"]

        # Try to parse as JSON
        if response_format and response_format.get("type") == "json_object":
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                logger.warning("LLM returned non-JSON despite json_object format, returning raw")
                return {"raw": content}
        return {"raw": content}


# Singleton
llm_client = LLMClient()
