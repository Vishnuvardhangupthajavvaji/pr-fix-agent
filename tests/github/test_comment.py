"""Tests for PR-Fix comment rendering."""

import pytest

from agent.contracts import RunReport, RunState, VerificationResult
from agent.github.comment import MARKER, render_comment


def _report(**changes: object) -> RunReport:
    values: dict[str, object] = {
        "run_id": "run-1",
        "state": RunState.READY,
        "base_sha": "base",
        "head_sha": "head",
        "summary": "A regression was fixed.",
        "fix_diff": "diff --git a/a.py b/a.py",
        "verification": VerificationResult(
            reproduced=True, target_passed=True, suite_passed=True, lint_passed=True
        ),
    }
    values.update(changes)
    return RunReport.model_validate(values)


def test_render_comment_uses_marker_and_required_format() -> None:
    """Render the marker, verified status, evidence, and run metadata."""
    comment = render_comment(_report())

    assert comment.startswith(MARKER)
    assert "### PR-Fix: VERIFIED" in comment
    assert "**Problem:** A regression was fixed." in comment
    assert "| Command | Result | Before fix | After fix |" in comment
    assert "Run ID: run-1, head SHA: head, cost: $0.00" in comment


def test_render_comment_blocks_recognizable_secrets() -> None:
    """Fail closed instead of publishing a report containing an access token."""
    with pytest.raises(ValueError, match="secret"):
        render_comment(_report(summary="token=ghp_abcdefghijklmnopqrstuvwx"))
