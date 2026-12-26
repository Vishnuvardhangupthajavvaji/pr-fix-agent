"""Offline tests for Gemini request and response conversion."""

from types import SimpleNamespace
from typing import Any

from google import genai

from agent.llm.gemini import GeminiClient


def test_system_instruction_and_roles(monkeypatch: Any) -> None:
    """System messages become configuration and assistant messages become model turns."""
    captured: dict[str, Any] = {}

    def generate_content(**kwargs: Any) -> Any:
        captured.update(kwargs)
        call = SimpleNamespace(name="example", args=None)
        part = SimpleNamespace(text=None, function_call=call)
        candidate = SimpleNamespace(
            finish_reason="STOP", content=SimpleNamespace(parts=[part])
        )
        return SimpleNamespace(
            candidates=[candidate], prompt_feedback=None, usage_metadata=None
        )

    monkeypatch.setattr(
        genai,
        "Client",
        lambda **kwargs: SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content)
        ),
    )
    response = GeminiClient(api_key="test").complete(
        model="test",
        messages=[
            {"role": "system", "content": "first"},
            {"role": "user", "content": "question"},
            {"role": "system", "content": "second"},
            {"role": "assistant", "content": "answer"},
        ],
        tool_schemas=[],
    )
    assert captured["config"].system_instruction == "first\n\nsecond"
    assert [content.role for content in captured["contents"]] == ["user", "model"]
    assert [content.parts[0].text for content in captured["contents"]] == [
        "question",
        "answer",
    ]
    assert response.tool_calls[0].arguments == {}
