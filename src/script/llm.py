"""Provider-agnostic LLM adapters (Groq default + Gemini secondary) with retry/backoff."""

from __future__ import annotations

import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx


class RateLimitError(RuntimeError):
    """Raised with a plain-English message when a free-tier API limit is exhausted."""


@dataclass(frozen=True)
class LLMResponse:
    """Normalized LLM completion response with timing and token usage."""

    text: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    wall_seconds: float
    model: str
    provider: str


class LLMAdapter(ABC):
    """Abstract provider-agnostic LLM interface."""

    provider_name: str
    model: str

    @abstractmethod
    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.4,
    ) -> LLMResponse:
        """Send a prompt expecting a JSON object response."""


def _post_with_retry(
    url: str,
    headers: dict[str, str],
    payload: dict,
    provider: str,
    max_retries: int = 2,
    base_delay_s: float = 1.5,
) -> tuple[dict, float]:
    """POST JSON with bounded exponential backoff on 429 / 5xx responses."""
    last_error: Exception | None = None
    start = time.perf_counter()

    with httpx.Client(timeout=25.0) as client:
        for attempt in range(max_retries + 1):
            try:
                resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    return resp.json(), time.perf_counter() - start

                if resp.status_code == 429:
                    retry_after = resp.headers.get("retry-after")
                    wait_s = float(retry_after) if retry_after else base_delay_s * (2**attempt)
                    if attempt == max_retries or wait_s > 15.0:
                        raise RateLimitError(
                            f"{provider} free-tier rate limit hit (HTTP 429). "
                            f"Wait ~{int(wait_s)}s or switch LLM_PROVIDER. Details: {resp.text[:240]}"
                        )
                    time.sleep(min(wait_s, 5.0))
                    continue

                if resp.status_code >= 500:
                    if attempt == max_retries:
                        raise RuntimeError(f"{provider} server error HTTP {resp.status_code}: {resp.text[:240]}")
                    time.sleep(base_delay_s * (2**attempt))
                    continue

                raise RuntimeError(f"{provider} API error HTTP {resp.status_code}: {resp.text[:300]}")

            except httpx.RequestError as exc:
                last_error = exc
                if attempt == max_retries:
                    raise RuntimeError(f"{provider} network error: {exc}") from exc
                time.sleep(base_delay_s * (2**attempt))

    raise RuntimeError(f"{provider} request failed: {last_error}")


class GroqAdapter(LLMAdapter):
    """Groq OpenAI-compatible adapter (default free-tier provider)."""

    provider_name = "groq"
    ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
    FALLBACK_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "openai/gpt-oss-120b",
    ) -> None:
        self.api_key = api_key or os.environ.get("GROQ_API_KEY", "").strip()
        if not self.api_key:
            raise ValueError("GROQ_API_KEY is not set in environment.")
        self.model = model

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.4,
    ) -> LLMResponse:
        candidates = [self.model] + [m for m in self.FALLBACK_MODELS if m != self.model]
        last_err: Exception | None = None

        for candidate in candidates:
            payload: dict = {
                "model": candidate,
                "temperature": temperature,
                "max_completion_tokens": 950 if "qwen" in candidate else 2048,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if "gpt-oss" in candidate:
                payload["reasoning_effort"] = "low"
            try:
                try:
                    data, elapsed = _post_with_retry(
                        url=self.ENDPOINT,
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        payload=payload,
                        provider=f"Groq({candidate})",
                        max_retries=2,
                    )
                except RuntimeError as exc:
                    if "json_validate_failed" not in str(exc):
                        raise
                    payload.pop("response_format", None)
                    data, elapsed = _post_with_retry(
                        url=self.ENDPOINT,
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        payload=payload,
                        provider=f"Groq({candidate})",
                        max_retries=2,
                    )
                self.model = candidate
                content = data["choices"][0]["message"]["content"] or ""
                if not content.strip():
                    raise RuntimeError(f"Groq({candidate}) returned empty content.")
                usage = data.get("usage", {})
                return LLMResponse(
                    text=content,
                    prompt_tokens=int(usage.get("prompt_tokens", 0)),
                    completion_tokens=int(usage.get("completion_tokens", 0)),
                    total_tokens=int(usage.get("total_tokens", 0)),
                    wall_seconds=elapsed,
                    model=candidate,
                    provider=self.provider_name,
                )
            except RateLimitError as exc:
                last_err = exc
                continue

        raise RateLimitError(str(last_err))


class GeminiAdapter(LLMAdapter):
    """Google Gemini REST adapter with automatic fallback across Flash models on 503/404."""

    provider_name = "gemini"
    FALLBACK_MODELS = (
        "gemini-3.5-flash",
        "gemini-2.5-flash",
        "gemini-3.8-flash",
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-flash-latest",
        "gemini-flash-lite-latest",
    )

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-3.5-flash",
    ) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not set in environment.")
        self.model = model

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.4,
    ) -> LLMResponse:
        candidates = [self.model] + [m for m in self.FALLBACK_MODELS if m != self.model]
        last_err: Exception | None = None

        from src.app.safety import redact_secrets

        for candidate in candidates:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{candidate}:generateContent"
            )
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": temperature,
                    "responseMimeType": "application/json",
                },
            }
            try:
                data, elapsed = _post_with_retry(
                    url=url,
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": self.api_key,
                    },
                    payload=payload,
                    provider=f"Gemini({candidate})",
                    max_retries=2,
                    base_delay_s=2.0,
                )
                content = data["candidates"][0]["content"]["parts"][0]["text"]
                usage = data.get("usageMetadata", {})
                prompt_tok = int(usage.get("promptTokenCount", 0))
                comp_tok = int(usage.get("candidatesTokenCount", 0))
                total_tok = int(usage.get("totalTokenCount", prompt_tok + comp_tok))
                return LLMResponse(
                    text=content,
                    prompt_tokens=prompt_tok,
                    completion_tokens=comp_tok,
                    total_tokens=total_tok,
                    wall_seconds=elapsed,
                    model=candidate,
                    provider=self.provider_name,
                )
            except RateLimitError as exc:
                last_err = exc
                continue
            except RuntimeError as exc:
                last_err = RuntimeError(redact_secrets(str(exc)))
                msg = str(last_err).lower()
                if "http 503" in msg or "http 404" in msg or "timed out" in msg or "timeout" in msg or "network error" in msg:
                    continue
                raise last_err from exc

        raise RuntimeError(f"All Gemini models failed. Last error: {redact_secrets(str(last_err))}")


def get_llm_adapter(provider: str | None = None) -> LLMAdapter:
    """Factory returning Groq (default) or Gemini based on LLM_PROVIDER."""
    selected = (provider or os.environ.get("LLM_PROVIDER", "groq")).strip().lower()
    if selected == "groq":
        return GroqAdapter()
    if selected == "gemini":
        return GeminiAdapter()
    raise ValueError(f"Unsupported LLM_PROVIDER: '{selected}'. Use 'groq' or 'gemini'.")
