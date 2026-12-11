"""Tests for the shared LLM client (Ollama and OpenAI-compatible APIs)."""
import json

import httpx
import pytest

from app.agents import llm_client
from app.core.config import settings


def test_active_model_prefers_llm_model_over_ollama_model(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "mistral:7b")
    monkeypatch.setattr(settings, "LLM_MODEL", "")
    assert llm_client.active_model_name() == "mistral:7b"

    monkeypatch.setattr(settings, "LLM_MODEL", "llama-3.3-70b-versatile")
    assert llm_client.active_model_name() == "llama-3.3-70b-versatile"


def test_openai_compatible_requires_api_key(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai_compatible")
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        llm_client.chat_json("Return JSON")


def test_openai_compatible_sends_chat_completions_request(monkeypatch):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(llm_client.httpx, "Client", client_factory)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai_compatible")
    monkeypatch.setattr(settings, "LLM_API_KEY", "test-secret-key")
    monkeypatch.setattr(settings, "LLM_API_BASE_URL", "https://api.example.com/v1/")
    monkeypatch.setattr(settings, "LLM_MODEL", "gemini-2.5-flash")

    content = llm_client.chat_json("hello", temperature=0.2, max_tokens=500)

    assert content == '{"ok": true}'
    assert captured["url"] == "https://api.example.com/v1/chat/completions"
    assert captured["auth"] == "Bearer test-secret-key"
    assert captured["body"]["model"] == "gemini-2.5-flash"
    assert captured["body"]["temperature"] == 0.2
    assert captured["body"]["max_tokens"] == 500
    assert captured["body"]["response_format"] == {"type": "json_object"}


def test_openai_compatible_retries_without_response_format_when_rejected(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        if "response_format" in body:
            return httpx.Response(400, text="response_format is not supported for this model")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"repaired": true}'}}]},
        )

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(
        llm_client.httpx,
        "Client",
        lambda *args, **kwargs: real_client(*args, transport=transport, **kwargs),
    )
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai_compatible")
    monkeypatch.setattr(settings, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(settings, "LLM_API_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setattr(settings, "LLM_MODEL", "free-model")

    content = llm_client.chat_json("hello")

    assert content == '{"repaired": true}'
    assert len(calls) == 2
    assert "response_format" in calls[0]
    assert "response_format" not in calls[1]


def test_strip_json_fences_handles_markdown_wrappers():
    assert llm_client.strip_json_fences('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert llm_client.strip_json_fences('{"a": 1}') == '{"a": 1}'
