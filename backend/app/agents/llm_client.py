"""Shared LLM client supporting local Ollama and OpenAI-compatible APIs."""
from __future__ import annotations

import re
from typing import Any

import httpx
from loguru import logger

from app.core.config import settings


def active_model_name() -> str:
    """Return the configured model name (LLM_MODEL, falling back to OLLAMA_MODEL)."""
    return settings.active_llm_model


def strip_json_fences(raw_content: str) -> str:
    """Remove optional ```json ... ``` markdown wrappers around a JSON object."""
    content = (raw_content or "").strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content, flags=re.IGNORECASE)
        content = re.sub(r"\s*```$", "", content)
        content = content.strip()
    return content


def _chat_ollama(
    prompt: str,
    *,
    temperature: float,
    max_tokens: int,
    json_schema: dict[str, Any] | None,
    client: Any | None = None,
) -> str:
    try:
        if client is None:
            import ollama

            client = ollama.Client(host=settings.OLLAMA_HOST)
        response = client.chat(
            model=active_model_name(),
            messages=[{"role": "user", "content": prompt}],
            format=json_schema if json_schema is not None else "json",
            options={"temperature": temperature, "num_predict": max_tokens},
        )
    except Exception as exc:
        logger.error("Ollama call failed: {}", exc)
        raise RuntimeError(f"Ollama unreachable: {exc}") from exc

    try:
        return response["message"]["content"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError("Ollama returned an unexpected response") from exc


def _chat_openai_compatible(
    prompt: str,
    *,
    temperature: float,
    max_tokens: int,
) -> str:
    if not settings.LLM_API_KEY.strip():
        raise RuntimeError(
            "LLM_API_KEY is not set. Add your API key to .env before using an external LLM API."
        )
    base_url = settings.LLM_API_BASE_URL.strip().rstrip("/")
    if not base_url:
        raise RuntimeError("LLM_API_BASE_URL is not set.")

    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.LLM_API_KEY.strip()}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": active_model_name(),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }

    try:
        with httpx.Client(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            response = client.post(url, headers=headers, json=payload)
            # Some providers/models reject response_format={"type": "json_object"} with 400.
            if response.status_code == 400 and "response_format" in response.text.lower():
                payload_without_format = {k: v for k, v in payload.items() if k != "response_format"}
                response = client.post(url, headers=headers, json=payload_without_format)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:300]
        logger.error("LLM API HTTP {} error: {}", exc.response.status_code, detail)
        raise RuntimeError(
            f"LLM API error ({exc.response.status_code}): {detail}"
        ) from exc
    except Exception as exc:
        logger.error("LLM API call failed: {}", exc)
        raise RuntimeError(f"LLM API unreachable: {exc}") from exc

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("LLM API returned an unexpected response format") from exc
    if not isinstance(content, str):
        raise RuntimeError("LLM API returned non-text content")
    return content


def chat_json(
    prompt: str,
    *,
    temperature: float = 0.1,
    max_tokens: int = 1200,
    json_schema: dict[str, Any] | None = None,
    ollama_client: Any | None = None,
) -> str:
    """Send a single prompt expecting JSON text back from the configured LLM provider."""
    provider = (settings.LLM_PROVIDER or "ollama").strip().lower()
    if provider == "ollama":
        return _chat_ollama(
            prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            json_schema=json_schema,
            client=ollama_client,
        )
    if provider in {"openai_compatible", "openai", "groq", "gemini", "openrouter"}:
        return _chat_openai_compatible(
            prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    raise RuntimeError(
        f"Unsupported LLM_PROVIDER '{settings.LLM_PROVIDER}'. Use 'ollama' or 'openai_compatible'."
    )
