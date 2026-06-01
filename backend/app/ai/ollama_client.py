from __future__ import annotations

from datetime import datetime
import json
import os
import re
from typing import Any, TypeVar
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ValidationError

from app.ai.prompts import health_test_prompt
from app.ai.schemas import ModelStatus, OllamaModelInfo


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
            available_names = {model.name for model in available_models}
            model_loaded = self.model_name in running_models if running_models else False
            selected_available = self.model_name in available_names
            warnings = _status_warnings(self.model_name, available_models)
            if self.model_name not in available_names and self.model_name not in running_models:
                message = "Selected Ollama model is not installed; deterministic matching still works."
                return ModelStatus(
                    enabled=True,
                    reachable=True,
                    base_url=self.base_url,
                    model_name=self.model_name,
                    selected_model=self.model_name,
                    selected_model_available=False,
                    available_models=available_models,
                    model_loaded=model_loaded,
                    error=f"Model '{self.model_name}' is not pulled in Ollama.",
                    last_tested_at=last_tested_at,
                    running_models=running_models,
                    warnings=[*warnings, message],
                    message=message,
                )
            return ModelStatus(
                enabled=True,
                reachable=True,
                base_url=self.base_url,
                model_name=self.model_name,
                selected_model=self.model_name,
                selected_model_available=selected_available,
                available_models=available_models,
                model_loaded=model_loaded,
                last_tested_at=last_tested_at,
                running_models=running_models,
                warnings=warnings,
                message="Local model ready.",
            )
        except OllamaError as exc:
            return ModelStatus(
                enabled=True,
                reachable=False,
                base_url=self.base_url,
                model_name=self.model_name,
                selected_model=self.model_name,
                selected_model_available=False,
                available_models=[],
                model_loaded=False,
                error=str(exc),
                last_tested_at=last_tested_at,
                running_models=[],
                warnings=["Local model unavailable; using rule-based matching."],
                message="Local model unavailable; using rule-based matching.",
            )

    def available_models(self) -> list[OllamaModelInfo]:
        payload = self._get_json("/api/tags")
        models = payload.get("models", [])
        if not isinstance(models, list):
            raise OllamaInvalidResponse("Ollama /api/tags returned malformed models.")
        return [_model_info(model, self.model_name) for model in models if isinstance(model, dict) and model.get("name")]

    def available_model_names(self) -> list[str]:
        return [model.name for model in self.available_models()]

    def running_models(self) -> list[str]:
        try:
            payload = self._get_json("/api/ps")
        except OllamaError:
            return []
        models = payload.get("models", [])
        if not isinstance(models, list):
            return []
        return [str(model.get("name")) for model in models if isinstance(model, dict) and model.get("name")]

    def test_prompt(self, model_name: str | None = None) -> dict[str, Any]:
        if model_name is None:
            return self.chat_json(health_test_prompt(), dict)
        return self.chat_json(health_test_prompt(), dict, model_name=model_name)

    def structured_json_call(
        self,
        messages: list[dict[str, str]],
        schema: type[T],
        model_name: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> T:
        if model_name is None and options is None:
            parsed = self.chat_json(messages, dict)
        else:
            parsed = self.chat_json(messages, dict, model_name=model_name, options=options)
        try:
            return schema.model_validate(parsed)
        except ValidationError as exc:
            raise OllamaInvalidResponse(f"Model JSON failed schema validation: {exc}") from exc

    def chat_json(
        self,
        messages: list[dict[str, str]],
        expected_type: type[dict[str, Any]],
        model_name: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        del expected_type
        model = model_name or self.model_name
        merged_options = {"temperature": self.temperature, "num_ctx": self.num_ctx}
        if options:
            merged_options.update(options)
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "keep_alive": self.keep_alive,
            "options": merged_options,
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
                model_name = str(payload.get("model") or self.model_name)
                raise OllamaModelMissing(f"Model '{model_name}' is missing or not available.")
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


def _model_info(model: dict[str, Any], selected_model: str, recommended_model: str = "gemma3:12b") -> OllamaModelInfo:
    details = model.get("details") if isinstance(model.get("details"), dict) else {}
    name = str(model.get("name") or model.get("model"))
    parameter_size = _string_or_none(details.get("parameter_size"))
    family = _string_or_none(details.get("family"))
    quantization_level = _string_or_none(details.get("quantization_level"))
    return OllamaModelInfo(
        name=name,
        model=_string_or_none(model.get("model")),
        modified_at=_string_or_none(model.get("modified_at")),
        size=_int_or_none(model.get("size")),
        digest=_string_or_none(model.get("digest")),
        family=family,
        parameter_size=parameter_size,
        quantization_level=quantization_level,
        recommended=name == recommended_model,
        selected=name == selected_model,
        likely_small_model=_looks_small(parameter_size),
        capability_unknown=not family and not parameter_size,
        details={str(key): value for key, value in details.items()},
    )


def _status_warnings(selected_model: str, available_models: list[OllamaModelInfo]) -> list[str]:
    warnings: list[str] = []
    selected = next((model for model in available_models if model.name == selected_model), None)
    if selected_model != "gemma3:12b":
        warnings.append(
            "gemma3:12b is the recommended local model for this project, but any installed Ollama model can be used. "
            "Smaller or weaker models may be less reliable for structured JSON and document ambiguity."
        )
    if selected and selected.capability_unknown:
        warnings.append("Selected model metadata does not report family or parameter size; structured JSON reliability is unknown.")
    return warnings


def _looks_small(parameter_size: str | None) -> bool:
    if not parameter_size:
        return False
    match = re.search(r"(\d+(?:\.\d+)?)\s*b", parameter_size.lower())
    return bool(match and float(match.group(1)) <= 4.0)


def _string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
