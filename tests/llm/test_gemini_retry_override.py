"""Offline coverage for retry backoff and model selection."""

from types import SimpleNamespace
from typing import Any

import pytest
from google import genai

from agent.llm.gemini import GeminiClient


def test_override_and_retry_backoff(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Retry two transient failures with the override and requested delays."""
    models: list[str] = []
    delays: list[int] = []

    def generate_content(**kwargs: Any) -> Any:
        models.append(kwargs["model"])
        if len(models) < 3:
            error = RuntimeError("temporary")
            error.status_code = 503  # type: ignore[attr-defined]
            raise error
        return SimpleNamespace(
            candidates=[
                SimpleNamespace(finish_reason="STOP", content=SimpleNamespace(parts=[]))
            ],
            prompt_feedback=None,
            usage_metadata=None,
        )

    monkeypatch.setenv("PR_FIX_MODEL", "override-model")
    monkeypatch.setattr(
        genai,
        "Client",
        lambda **kwargs: SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content)
        ),
    )
    monkeypatch.setattr("agent.llm.gemini.time.sleep", delays.append)
    GeminiClient(api_key="test").complete(
        model="original", messages=[], tool_schemas=[]
    )
    assert models == ["override-model"] * 3
    assert delays == [2, 4]
    assert capsys.readouterr().err.count("Gemini retry") == 2
