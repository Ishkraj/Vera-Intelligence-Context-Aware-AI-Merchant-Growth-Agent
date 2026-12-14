"""Configurable Multi-Provider LLM Client with Retries, Timeouts & Circuit Breaker (#19)."""

from __future__ import annotations

import logging
import time
from typing import Optional

import httpx

from vera.config import Settings, get_settings

logger = logging.getLogger("vera.llm")


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, recovery_seconds: int = 60) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self.failures = 0
        self.opened_at: Optional[float] = None

    def allow_request(self) -> bool:
        if self.opened_at is None:
            return True
        if (time.time() - self.opened_at) >= self.recovery_seconds:
            # Half-open trial
            return True
        return False

    def record_success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = time.time()


class LLMClient:
    """Calls configured LLM provider with strict timeout, bounded retries, and circuit breaker."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.breaker = CircuitBreaker(failure_threshold=3, recovery_seconds=45)

    @property
    def is_configured(self) -> bool:
        if self.settings.llm_provider == "ollama":
            return bool(self.settings.llm_base_url or self.settings.llm_model)
        return bool(self.settings.llm_api_key)

    def active_model_label(self) -> str:
        if not self.is_configured:
            return "vera-hybrid-deterministic-v1"
        model = self.settings.llm_model or self._default_model()
        return f"{self.settings.llm_provider}:{model}"

    def _default_model(self) -> str:
        defaults = {
            "openai": "gpt-4o-mini",
            "anthropic": "claude-3-5-haiku-latest",
            "gemini": "gemini-2.0-flash",
            "deepseek": "deepseek-chat",
            "groq": "llama-3.1-70b-versatile",
            "openrouter": "openai/gpt-4o-mini",
            "ollama": "llama3",
        }
        return defaults.get(self.settings.llm_provider, "gpt-4o-mini")

    def complete(self, system_prompt: str, user_prompt: str, temperature: float = 0.0, max_tokens: int = 450) -> Optional[str]:
        if not self.is_configured:
            return None
        if not self.breaker.allow_request():
            logger.warning("LLM circuit breaker open; using deterministic fallback")
            return None

        attempts = max(1, 1 + self.settings.llm_max_retries)
        for attempt in range(attempts):
            try:
                text = self._dispatch(system_prompt, user_prompt, temperature, max_tokens)
                if text and text.strip():
                    self.breaker.record_success()
                    return text.strip()
            except Exception as exc:
                logger.warning("LLM call attempt %d failed (%s); falling back safely", attempt + 1, type(exc).__name__)
                self.breaker.record_failure()
        return None

    def _dispatch(self, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> str:
        provider = self.settings.llm_provider
        model = self.settings.llm_model or self._default_model()
        key = self.settings.llm_api_key
        timeout = self.settings.llm_timeout_seconds

        if provider in ("openai", "deepseek", "groq", "openrouter"):
            url_map = {
                "openai": "https://api.openai.com/v1/chat/completions",
                "deepseek": "https://api.deepseek.com/v1/chat/completions",
                "groq": "https://api.groq.com/openai/v1/chat/completions",
                "openrouter": "https://openrouter.ai/api/v1/chat/completions",
            }
            url = self.settings.llm_base_url or url_map[provider]
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            with httpx.Client(timeout=timeout) as client:
                r = client.post(url, json=payload, headers=headers)
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"]

        if provider == "anthropic":
            url = self.settings.llm_base_url or "https://api.anthropic.com/v1/messages"
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            }
            with httpx.Client(timeout=timeout) as client:
                r = client.post(url, json=payload, headers=headers)
                r.raise_for_status()
                return r.json()["content"][0]["text"]

        if provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
            }
            with httpx.Client(timeout=timeout) as client:
                r = client.post(url, json=payload)
                r.raise_for_status()
                return r.json()["candidates"][0]["content"]["parts"][0]["text"]

        if provider == "ollama":
            base = (self.settings.llm_base_url or "http://localhost:11434").rstrip("/")
            payload = {
                "model": model,
                "prompt": f"{system_prompt}\n\n{user_prompt}",
                "stream": False,
                "options": {"temperature": temperature},
            }
            with httpx.Client(timeout=timeout) as client:
                r = client.post(f"{base}/api/generate", json=payload)
                r.raise_for_status()
                return r.json()["response"]

        raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")
