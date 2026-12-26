"""Regression tests for generated diff instructions and diagnostics."""

from pathlib import Path

import pytest
from test_machine import build, context, reply, verification


def test_diff_instructions_describe_required_patches(tmp_path: Path) -> None:
    """Request a failing new test and a fix for the source shown in the PR."""
    machine, llm = build(
        tmp_path,
        [
            reply('{"fixable":true,"category":"bug","risk":"low","evidence":"x"}'),
            reply('{"test_diff":"test"}'),
            reply('{"fix_diff":"fix"}'),
        ],
        [verification(True)],
    )
    machine.run(context(tmp_path))
    test_prompt = llm.calls[1]["messages"][1]["content"]
    fix_prompt = llm.calls[2]["messages"][1]["content"]
    assert "--- /dev/null" in test_prompt and "+++ b/tests/test_repro.py" in test_prompt
    assert "fails before the fix" in test_prompt
    assert "two blank lines" in test_prompt
    assert "trailing newline" in test_prompt
    assert "--- a/" in fix_prompt and "+++ b/" in fix_prompt
    assert "source file shown in the PR diff" in fix_prompt


@pytest.mark.parametrize("raw", ['{"test_diff":""}', "not valid json"])
def test_invalid_diff_reports_response_excerpt(tmp_path: Path, raw: str) -> None:
    """Include a short diagnostic when the model returns invalid or empty data."""
    machine, _ = build(
        tmp_path,
        [
            reply('{"fixable":true,"category":"bug","risk":"low","evidence":"x"}'),
            reply(raw),
        ],
        [],
    )
    report = machine.run(context(tmp_path))
    assert f"invalid test_diff response: {raw!r}" in report.summary
