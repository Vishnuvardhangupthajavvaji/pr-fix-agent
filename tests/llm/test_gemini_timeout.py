"""Test Gemini timeout configuration and retry behavior without network access."""

from types import SimpleNamespace
from typing import Any

from google import genai

from agent.llm.gemini import GeminiClient


def test_timeout_is_configured_and_retried(monkeypatch: Any) -> None:
    """Retry a timed-out request using the configured 120-second timeout."""
    captured: dict[str, Any] = {}
    calls = 0

    def generate_content(**kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError("timed out")
        return SimpleNamespace(
            candidates=[
                SimpleNamespace(finish_reason="STOP", content=SimpleNamespace(parts=[]))
            ],
            prompt_feedback=None,
            usage_metadata=None,
        )

    def client(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content)
        )

    monkeypatch.setattr(genai, "Client", client)
    monkeypatch.setattr("agent.llm.gemini.time.sleep", lambda _: None)
    GeminiClient(api_key="test").complete(model="test", messages=[], tool_schemas=[])
    assert captured["http_options"].timeout == 120_000
    assert calls == 2
