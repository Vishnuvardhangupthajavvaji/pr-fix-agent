"""Test progress output during orchestration."""

from pathlib import Path

import pytest
from test_machine import build, context, reply, verification


def test_progress_reports_each_attempt(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Write each entered stage and attempt number to stderr."""
    responses = [reply('{"fixable":true,"category":"bug","risk":"low","evidence":"x"}')]
    responses += [reply('{"test_diff":"d"}'), reply('{"fix_diff":"d"}')] * 2
    machine, _ = build(tmp_path, responses, [verification(False), verification(True)])
    machine.run(context(tmp_path))
    output = capsys.readouterr().err
    assert "PR-Fix: TRIAGE" in output
    for attempt in (1, 2):
        for stage in ("REPRODUCE", "PATCH", "VERIFY"):
            assert f"PR-Fix: {stage} (attempt {attempt})" in output
