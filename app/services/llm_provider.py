"""Model-provider abstraction for local Ollama inference and explicit external APIs."""

from __future__ import annotations

import os
import time
from typing import Any, Optional

import requests


class LLMProviderError(Exception):
    """Raised when an LLM provider is unavailable, misconfigured, or returns an error."""


class LLMProvider:
    """Common interface for local and external LLM providers."""

    provider_name: str = "base"
    model_name: str = ""

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        raise NotImplementedError


class OllamaProvider(LLMProvider):
    """Local Ollama chat inference provider (default, privacy-preserving)."""

    provider_name = "ollama"

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "",
        timeout: int = 150,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model.strip()
        self.timeout = timeout

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        if not self.model_name:
            raise LLMProviderError(
                "No Ollama model selected. Select an installed model or set OLLAMA_MODEL in .env."
            )

        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": temperature, "num_predict": 750},
        }
        start = time.perf_counter()
        try:
            resp = requests.post(url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            raise LLMProviderError(
                f"Local Ollama server at {self.base_url} is unavailable: {exc}"
            ) from exc
        except ValueError as exc:
            raise LLMProviderError("Ollama returned invalid JSON.") from exc

        if data.get("error"):
            raise LLMProviderError(f"Ollama error: {data['error']}")

        content = (data.get("message") or {}).get("content") or data.get("response") or ""
        if not str(content).strip():
            raise LLMProviderError(
                f"Ollama model '{self.model_name}' returned an empty response."
            )

        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        return {
            "text": str(content).strip(),
            "provider": self.provider_name,
            "model": self.model_name,
            "latency_ms": elapsed_ms,
        }


class APIProvider(LLMProvider):
    """Explicit opt-in external OpenAI-compatible API provider (never used silently)."""

    provider_name = "api"

    def __init__(
        self,
        api_key: str = "",
        model: str = "",
        base_url: str = "https://api.openai.com/v1",
        timeout: int = 45,
        explicit_consent: bool = False,
    ) -> None:
        self.api_key = api_key.strip()
        self.model_name = model.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.explicit_consent = explicit_consent

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        if not self.explicit_consent:
            raise LLMProviderError(
                "External API requires explicit user consent before transmitting research queries."
            )
        if not self.api_key:
            raise LLMProviderError("External API key is not configured (API_KEY).")
        if not self.model_name:
            raise LLMProviderError("External API model is not configured (API_MODEL).")

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        start = time.perf_counter()
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            raise LLMProviderError(f"External API request failed: {exc}") from exc
        except ValueError as exc:
            raise LLMProviderError("External API returned invalid JSON.") from exc

        choices = data.get("choices") or []
        content = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        if not str(content).strip():
            raise LLMProviderError("External API returned an empty response.")

        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        return {
            "text": str(content).strip(),
            "provider": self.provider_name,
            "model": self.model_name,
            "latency_ms": elapsed_ms,
        }


def list_ollama_models(base_url: str = "http://localhost:11434", timeout: int = 3) -> dict[str, Any]:
    """Query local Ollama /api/tags to discover installed models without hardcoding."""
    try:
        resp = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=timeout)
        resp.raise_for_status()
        models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
        return {"reachable": True, "models": models}
    except Exception as exc:
        return {"reachable": False, "models": [], "error": str(exc)}


def create_provider(
    provider_name: str = "ollama",
    model: Optional[str] = None,
    explicit_api_consent: bool = False,
    ollama_base_url: Optional[str] = None,
    api_base_url: Optional[str] = None,
    api_key: Optional[str] = None,
) -> LLMProvider:
    """Instantiate the requested provider explicitly; never silently fall back to external API."""
    chosen = (provider_name or "ollama").strip().lower()
    if chosen == "ollama":
        return OllamaProvider(
            base_url=ollama_base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            model=(model if model is not None else os.getenv("OLLAMA_MODEL", "")),
        )
    if chosen == "api":
        api_enabled = os.getenv("API_ENABLED", "false").lower() == "true"
        resolved_key = api_key if api_key is not None else os.getenv("API_KEY", "")
        if not api_enabled and not resolved_key:
            raise LLMProviderError(
                "External API provider is disabled. Enable API_ENABLED=true and set API_KEY to use it."
            )
        return APIProvider(
            api_key=resolved_key,
            model=(model if model is not None else os.getenv("API_MODEL", "")),
            base_url=api_base_url or os.getenv("API_BASE_URL", "https://api.openai.com/v1"),
            explicit_consent=explicit_api_consent,
        )
    raise LLMProviderError(f"Unsupported LLM provider: '{chosen}'.")
