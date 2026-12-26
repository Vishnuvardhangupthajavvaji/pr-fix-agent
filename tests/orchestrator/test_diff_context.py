"""Test passing a guarded PR diff to each model stage."""

from pathlib import Path
from typing import Any

from test_machine import build, context, reply, verification

from agent.contracts import RunState, ToolResult


class FakeGateway:
    """Return one deterministic PR diff."""

    def __init__(self) -> None:
        self.calls = 0

    def run(
        self, ctx: Any, state: RunState, name: str, args: dict[str, Any]
    ) -> ToolResult:
        """Record the request and return a complete diff."""
        self.calls += 1
        assert state == RunState.TRIAGE and name == "git_diff" and args == {}
        return ToolResult(
            ok=True, data={"diff": "@@ -1 +1 @@\n+change", "truncated": False}
        )


def test_diff_is_fetched_once_and_included_in_every_prompt(tmp_path: Path) -> None:
    """Include the same diff in the untrusted data of all three model calls."""
    machine, llm = build(
        tmp_path,
        [
            reply('{"fixable":true,"category":"bug","risk":"low","evidence":"x"}'),
            reply('{"test_diff":"test"}'),
            reply('{"fix_diff":"fix"}'),
        ],
        [verification(True)],
    )
    gateway = FakeGateway()
    machine.gateway = gateway  # type: ignore[assignment]
    assert machine.run(context(tmp_path)).state == RunState.READY
    assert gateway.calls == 1
    for call in llm.calls:
        message = call["messages"][1]["content"]
        assert "<UNTRUSTED_DATA>" in message
        assert (
            "@@ -1 +1 @@\n+change"
            in message.split("<UNTRUSTED_DATA>")[1].split("</UNTRUSTED_DATA>")[0]
        )


def test_triage_escalation_includes_evidence(tmp_path: Path) -> None:
    """Preserve the triage explanation when a human must review the run."""
    machine, _ = build(
        tmp_path,
        [
            reply(
                '{"fixable":false,"category":"bug","risk":"low","evidence":"needs context"}'
            )
        ],
        [],
    )
    assert (
        machine.run(context(tmp_path)).summary
        == "triage requires human review: needs context"
    )
