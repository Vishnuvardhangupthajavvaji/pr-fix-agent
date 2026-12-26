"""Regression coverage for critical triage decisions."""

from pathlib import Path

from test_machine import build, context, reply

from agent.contracts import RunState


def test_critical_risk_escalates(tmp_path: Path) -> None:
    """Escalate a critical triage decision even if the model says it is fixable."""
    machine, llm = build(
        tmp_path,
        [
            reply(
                '{"fixable":true,"category":"bug","risk":"critical","evidence":"high impact"}'
            )
        ],
        [],
    )
    report = machine.run(context(tmp_path))
    assert report.state == RunState.ESCALATED
    assert "high impact" in report.summary
    assert len(llm.calls) == 1
