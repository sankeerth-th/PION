from __future__ import annotations

from datetime import datetime
import json
import os
from typing import Any, TypeVar
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ValidationError

from app.ai.prompts import health_test_prompt
from app.ai.schemas import ModelStatus


T = TypeVar("T", bound=BaseModel)


class OllamaError(RuntimeError):
    pass


class OllamaUnavailable(OllamaError):
    pass


class OllamaModelMissing(OllamaError):
    pass


class OllamaInvalidResponse(OllamaError):
    pass


class OllamaClient:
    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model_name: str = "gemma3:12b",
        timeout_seconds: int = 120,
        temperature: float = 0.1,
        num_ctx: int = 8192,
        keep_alive: str = "10m",
    ) -> None:
        self.base_url = _validate_base_url(base_url).rstrip("/")
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive

    def status(self) -> ModelStatus:
        last_tested_at = datetime.utcnow().isoformat(timespec="seconds")
        try:
            running_models = self.running_models()
            available_models = self.available_models()
            model_loaded = self.model_name in running_models if running_models else False
            if self.model_name not in available_models and self.model_name not in running_models:
                return ModelStatus(
                    enabled=True,
                    reachable=True,
                    base_url=self.base_url,
                    model_name=self.model_name,
                    model_loaded=model_loaded,
                    error=f"Model '{self.model_name}' is not pulled in Ollama.",
                    last_tested_at=last_tested_at,
                    running_models=running_models,
                )
            return ModelStatus(
                enabled=True,
                reachable=True,
                base_url=self.base_url,
                model_name=self.model_name,
                model_loaded=model_loaded,
                last_tested_at=last_tested_at,
                running_models=running_models,
            )
        except OllamaError as exc:
            return ModelStatus(
                enabled=True,
                reachable=False,
                base_url=self.base_url,
                model_name=self.model_name,
                model_loaded=False,
                error=str(exc),
                last_tested_at=last_tested_at,
                running_models=[],
            )

    def available_models(self) -> list[str]:
        payload = self._get_json("/api/tags")
        models = payload.get("models", [])
        if not isinstance(models, list):
            raise OllamaInvalidResponse("Ollama /api/tags returned malformed models.")
        return [str(model.get("name")) for model in models if isinstance(model, dict) and model.get("name")]

    def running_models(self) -> list[str]:
        try:
            payload = self._get_json("/api/ps")
        except OllamaError:
            return []
        models = payload.get("models", [])
        if not isinstance(models, list):
            return []
        return [str(model.get("name")) for model in models if isinstance(model, dict) and model.get("name")]

    def test_prompt(self) -> dict[str, Any]:
        return self.chat_json(health_test_prompt(), dict)

    def structured_json_call(self, messages: list[dict[str, str]], schema: type[T]) -> T:
        parsed = self.chat_json(messages, dict)
        try:
            return schema.model_validate(parsed)
        except ValidationError as exc:
            raise OllamaInvalidResponse(f"Model JSON failed schema validation: {exc}") from exc

    def chat_json(self, messages: list[dict[str, str]], expected_type: type[dict[str, Any]]) -> dict[str, Any]:
        del expected_type
        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            "format": "json",
            "keep_alive": self.keep_alive,
            "options": {"temperature": self.temperature, "num_ctx": self.num_ctx},
        }
        response_json = self._post_json("/api/chat", payload)
        message = response_json.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise OllamaInvalidResponse("Ollama chat response did not include message.content.")
        content = message["content"].strip()
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise OllamaInvalidResponse("Ollama returned invalid JSON.") from exc
        if not isinstance(parsed, dict):
            raise OllamaInvalidResponse("Ollama returned JSON that was not an object.")
        return parsed

    def _get_json(self, path: str) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=min(self.timeout_seconds, 20)) as client:
                response = client.get(f"{self.base_url}{path}")
            response.raise_for_status()
            payload = response.json()
        except httpx.ConnectError as exc:
            raise OllamaUnavailable("Ollama is not running or refused the connection.") from exc
        except httpx.TimeoutException as exc:
            raise OllamaUnavailable("Ollama status request timed out.") from exc
        except httpx.HTTPStatusError as exc:
            raise OllamaUnavailable(f"Ollama returned HTTP {exc.response.status_code}.") from exc
        except (json.JSONDecodeError, ValueError) as exc:
            raise OllamaInvalidResponse("Ollama status response was not valid JSON.") from exc
        if not isinstance(payload, dict):
            raise OllamaInvalidResponse("Ollama status response was not a JSON object.")
        return payload

    def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(f"{self.base_url}{path}", json=payload)
            if response.status_code == 404:
                raise OllamaModelMissing(f"Model '{self.model_name}' is missing or not available.")
            response.raise_for_status()
            parsed = response.json()
        except httpx.ConnectError as exc:
            raise OllamaUnavailable("Ollama is not running or refused the connection.") from exc
        except httpx.TimeoutException as exc:
            raise OllamaUnavailable("Ollama request timed out. The first model load may need a higher timeout.") from exc
        except httpx.HTTPStatusError as exc:
            raise OllamaUnavailable(f"Ollama returned HTTP {exc.response.status_code}.") from exc
        except (json.JSONDecodeError, ValueError) as exc:
            raise OllamaInvalidResponse("Ollama response was not valid JSON.") from exc
        if not isinstance(parsed, dict):
            raise OllamaInvalidResponse("Ollama response was not a JSON object.")
        if isinstance(parsed.get("error"), str):
            error = parsed["error"]
            if "not found" in error.lower() or "pull" in error.lower():
                raise OllamaModelMissing(error)
            raise OllamaUnavailable(error)
        return parsed


def _validate_base_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Ollama URL must use http or https.")
    host = parsed.hostname
    if not host:
        raise ValueError("Ollama URL must include a host.")
    allow_external = os.getenv("POIN_ALLOW_EXTERNAL_OLLAMA", "").lower() in {"1", "true", "yes"}
    if not allow_external and host.lower() not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("External Ollama URLs are blocked by default. Set POIN_ALLOW_EXTERNAL_OLLAMA=1 only for dev testing.")
    return base_url
