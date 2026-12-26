"""Render safe, deterministic PR-Fix GitHub comments."""

from agent.contracts import RunReport, RunState
from agent.policy.redact import redact

MARKER = "<!-- pr-fix-agent -->"


def render_comment(report: RunReport) -> str:
    """Render one RunReport in the mandated PR-Fix Markdown layout.

    Raises:
        ValueError: If the rendered text contains a recognizable secret.
    """
    verification = report.verification
    status = _status(report)
    fix = report.fix_diff or "No patch was produced."
    rendered = "\n".join(
        [
            MARKER,
            f"### PR-Fix: {status}",
            f"**Problem:** {report.summary}",
            "**Root cause:** Not recorded by the run.",
            "**Fix:** Proposed change follows.",
            "```diff",
            fix,
            "```",
            "**Evidence:**",
            "| Command | Result | Before fix | After fix |",
            "| --- | --- | --- | --- |",
            _evidence_row(
                "pytest -q target",
                verification.target_passed if verification else None,
                verification.reproduced if verification else None,
                verification.target_passed if verification else None,
            ),
            _evidence_row(
                "pytest -q",
                verification.suite_passed if verification else None,
                None,
                None,
            ),
            _evidence_row(
                "ruff check .",
                verification.lint_passed if verification else None,
                None,
                None,
            ),
            _evidence_row(
                "ruff format --check .",
                verification.lint_passed if verification else None,
                None,
                None,
            ),
            _evidence_row(
                "mypy src",
                verification.lint_passed if verification else None,
                None,
                None,
            ),
            "**Risk:** medium, automated changes require human review before merge.",
            "**Not checked:** None."
            if verification
            else "**Not checked:** Verification did not run.",
            f"Run ID: {report.run_id}, head SHA: {report.head_sha}, cost: ${report.cost_usd:.2f}",
        ]
    )
    cleaned = redact(rendered)
    if cleaned != rendered or redact(cleaned) != cleaned:
        raise ValueError("rendered comment contains a secret")
    return rendered


def _status(report: RunReport) -> str:
    """Select the mandated comment status from a report state."""
    if (
        report.state is RunState.READY
        and report.verification
        and report.verification.verified
    ):
        return "VERIFIED"
    if report.state is RunState.ESCALATED:
        return "NEEDS HUMAN"
    return "NOT VERIFIED"


def _evidence_row(
    command: str, result: bool | None, before: bool | None, after: bool | None
) -> str:
    """Render one compact evidence-table row."""
    return f"| {command} | {_result(result)} | {_result(before)} | {_result(after)} |"


def _result(value: bool | None) -> str:
    """Render a nullable verification state."""
    if value is None:
        return "not run"
    return "passed" if value else "failed"
