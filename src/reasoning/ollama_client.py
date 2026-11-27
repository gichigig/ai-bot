"""Local Ollama client strictly enforcing local-only inference (Rule 3)."""
from abc import ABC, abstractmethod
import json
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from src.core.config import AppConfig


class OllamaClientError(Exception):
    """Raised when Ollama request fails or connection is rejected."""
    pass


class RemoteInferenceProhibitedError(OllamaClientError):
    """Raised when a non-local endpoint is configured, violating Rule 3."""
    pass


class BaseOllamaClient(ABC):
    """Abstract interface for Ollama inference."""

    @abstractmethod
    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """Send chat messages to model and return raw content string."""
        pass


class OllamaClient(BaseOllamaClient):
    """
    Communicates strictly with local Ollama daemon via HTTP.
    
    STRICT POLICY (Rule 3):
    All reasoning must use the locally installed Qwen model through Ollama.
    Remote inference endpoints and third-party cloud APIs are strictly rejected.
    """

    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or AppConfig()
        self._verify_local_endpoint(self.config.ollama_base_url)

    def _verify_local_endpoint(self, url: str) -> None:
        """Enforce that only localhost/127.0.0.1 is permitted (Rule 3)."""
        parsed = urllib.parse.urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if hostname not in ("localhost", "127.0.0.1", "::1"):
            raise RemoteInferenceProhibitedError(
                f"Prohibited endpoint '{url}'. All AI inference must happen locally through Ollama (Rule 3)."
            )

    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """Call Ollama /api/chat endpoint with local Qwen model."""
        endpoint = f"{self.config.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": model or self.config.ollama_model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature if temperature is not None else self.config.temperature,
            },
        }

        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=data_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.config.model_timeout_seconds) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
                return resp_data.get("message", {}).get("content", "")
        except urllib.error.URLError as e:
            raise OllamaClientError(f"Failed to connect to local Ollama at {endpoint}: {e}")
        except Exception as e:
            raise OllamaClientError(f"Error during Ollama inference: {e}")


class MockOllamaClient(BaseOllamaClient):
    """In-memory mock client returning predefined or queued responses for testing."""

    def __init__(self):
        self.queued_responses: List[str] = []
        self.call_history: List[List[Dict[str, str]]] = []

    def queue_response(self, response_text: str) -> None:
        """Queue a mock model response."""
        self.queued_responses.append(response_text)

    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> str:
        self.call_history.append(messages)
        if self.queued_responses:
            return self.queued_responses.pop(0)
        return '{"action_type": "finish_task", "summary": "Default mock complete", "success": true, "expected_result": "Done"}'
