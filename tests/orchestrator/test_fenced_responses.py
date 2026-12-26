"""Regression coverage for fenced model responses."""

import json
from pathlib import Path

from test_machine import build, context, reply, verification

from agent.contracts import RunState


def test_fenced_triage_and_diffs(tmp_path: Path) -> None:
    """Parse fenced triage and remove diff fences before verification."""
    machine, _ = build(
        tmp_path,
        [
            reply(
                '  ```json\n{"fixable":true,"category":"bug","risk":"low","evidence":"test"}\n```  '
            ),
            reply(json.dumps({"test_diff": "```diff\n+test\n```"})),
            reply(json.dumps({"fix_diff": "```\n+fix\n```"})),
        ],
        [verification(True)],
    )
    report = machine.run(context(tmp_path))
    assert report.state == RunState.READY
    assert report.test_diff == "+test\n"
    assert report.fix_diff == "+fix\n"
