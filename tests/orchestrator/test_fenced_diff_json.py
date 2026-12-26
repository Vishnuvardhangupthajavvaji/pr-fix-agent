"""Regression coverage for fenced JSON diff responses."""

from pathlib import Path

from test_machine import build, context, reply, verification

from agent.contracts import RunState


def test_fenced_diff_json_responses(tmp_path: Path) -> None:
    """Parse fenced JSON responses for both generated diffs."""
    machine, _ = build(
        tmp_path,
        [
            reply('{"fixable":true,"category":"bug","risk":"low","evidence":"test"}'),
            reply('  ```json\n{"test_diff":"test patch"}\n```  '),
            reply('```json\n{"fix_diff":"fix patch"}\n```'),
        ],
        [verification(True)],
    )
    report = machine.run(context(tmp_path))
    assert report.state == RunState.READY
    assert report.test_diff == "test patch"
    assert report.fix_diff == "fix patch"
