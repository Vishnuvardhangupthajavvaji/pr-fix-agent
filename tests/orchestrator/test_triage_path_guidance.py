"""Tests for the triage model's path guidance."""

from pathlib import Path

from test_machine import build, context, reply


def test_triage_prompt_distinguishes_normal_paths_from_forbidden_paths(
    tmp_path: Path,
) -> None:
    """Provide the real triage schema and distinguish normal files from denied paths."""
    machine, llm = build(
        tmp_path,
        [reply('{"fixable":false,"category":"bug","risk":"low","evidence":"unclear"}')],
        [],
    )
    machine.run(context(tmp_path))
    prompt = llm.calls[0]["messages"][1]["content"]
    assert "src/" in prompt and "tests/" in prompt
    assert "newly created" in prompt
    assert "existing tests" in prompt
    assert ".github/workflows/" in prompt and ".env" in prompt
    assert "fixable: false" in prompt
