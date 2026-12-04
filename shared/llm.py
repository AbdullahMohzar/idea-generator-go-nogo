from __future__ import annotations

import logging
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    fallback_used: bool
    cost_usd: float


class LLMProvider(ABC):
    """Pluggable LLM completion interface so providers can be swapped or mocked."""

    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> LLMResponse:
        raise NotImplementedError


class LLMError(RuntimeError):
    """Raised when both primary and fallback LLM providers fail."""


class GeminiGroqClient(LLMProvider):
    """Calls Gemini REST API first and falls back to Groq OpenAI-compatible API."""

    def __init__(
        self,
        *,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
        groq_api_key: str | None = None,
        groq_model: str | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.gemini_api_key: str = (
            gemini_api_key if gemini_api_key is not None else (os.getenv("GEMINI_API_KEY") or "")
        )
        self.gemini_model: str = gemini_model or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
        self.groq_api_key: str = (
            groq_api_key if groq_api_key is not None else (os.getenv("GROQ_API_KEY") or "")
        )
        self.groq_model: str = groq_model or os.getenv("GROQ_MODEL") or "llama-3.3-70b-versatile"
        self.timeout_seconds = timeout_seconds

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> LLMResponse:
        primary_error: Exception | None = None

        if self.gemini_api_key:
            try:
                return await self._call_gemini(
                    system_prompt,
                    user_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                )
            except Exception as exc:
                primary_error = exc
                logger.warning(
                    "LLM primary provider gemini failed (%s); falling back to groq",
                    type(exc).__name__,
                )

        if self.groq_api_key:
            try:
                return await self._call_groq(
                    system_prompt,
                    user_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                    fallback_used=primary_error is not None,
                )
            except Exception as exc:
                raise LLMError(
                    f"Both Gemini ({primary_error}) and Groq ({exc}) failed"
                ) from exc

        if primary_error is not None:
            raise LLMError(f"Gemini failed and GROQ_API_KEY is not set: {primary_error}")
        raise LLMError("Neither GEMINI_API_KEY nor GROQ_API_KEY is configured")

    async def _call_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.gemini_model}:generateContent"
        )
        generation_config: dict[str, object] = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload: dict[str, object] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post(
                url,
                params={"key": self.gemini_api_key},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        latency_ms = int((time.perf_counter() - t0) * 1000)
        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini returned empty candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        usage = data.get("usageMetadata") or {}
        tokens_in = int(usage.get("promptTokenCount", 0))
        tokens_out = int(usage.get("candidatesTokenCount", 0))
        # Rough Gemini Flash estimate ($0.10/M input, $0.40/M output)
        cost_usd = round((tokens_in * 0.10 + tokens_out * 0.40) / 1_000_000, 6)
        return LLMResponse(
            text=text,
            provider="gemini",
            model=self.gemini_model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=latency_ms,
            fallback_used=False,
            cost_usd=cost_usd,
        )

    async def _call_groq(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        fallback_used: bool,
    ) -> LLMResponse:
        url = "https://api.groq.com/openai/v1/chat/completions"
        payload: dict[str, object] = {
            "model": self.groq_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {self.groq_api_key}"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        latency_ms = int((time.perf_counter() - t0) * 1000)
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("Groq returned empty choices")
        text = str(choices[0].get("message", {}).get("content", "")).strip()
        usage = data.get("usage") or {}
        tokens_in = int(usage.get("prompt_tokens", 0))
        tokens_out = int(usage.get("completion_tokens", 0))
        cost_usd = round((tokens_in * 0.59 + tokens_out * 0.79) / 1_000_000, 6)
        return LLMResponse(
            text=text,
            provider="groq",
            model=self.groq_model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=latency_ms,
            fallback_used=fallback_used,
            cost_usd=cost_usd,
        )
