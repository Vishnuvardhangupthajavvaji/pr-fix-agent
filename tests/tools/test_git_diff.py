"""Offline tests for the guarded Git diff tool."""

import subprocess
from pathlib import Path
from typing import Any

from test_gateway import FakeSandbox

from agent.contracts import RunContext, RunState
from agent.tools.gateway import Gateway


def test_gateway_diff_filters_paths_and_redacts(
    monkeypatch: Any, tmp_path: Path
) -> None:
    """Never request excluded paths in a diff; redact its returned text."""
    calls: list[list[str]] = []

    def run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append(argv)
        if "--name-only" in argv:
            output = b"safe.py\0private.txt\0"
        else:
            output = b"@@ -1 +1 @@\n+token=ghp_abcdefghijklmnopqrstuvwx\n"
        return subprocess.CompletedProcess(argv, 0, stdout=output, stderr=b"")

    monkeypatch.setattr(
        "agent.tools.git_diff.exclusions", lambda repo, sha: "private.txt"
    )
    monkeypatch.setattr("agent.tools.git_diff.subprocess.run", run)
    ctx = RunContext(
        run_id="1", repo_path=tmp_path, base_sha="a" * 40, head_sha="b" * 40, task=""
    )
    result = Gateway(FakeSandbox(), Path("skills.yaml")).run(
        ctx, RunState.TRIAGE, "git_diff", {}
    )
    assert result.ok
    assert ":(literal)safe.py" in calls[1]
    assert not any("private.txt" in arg for arg in calls[1])
    assert "ghp_" not in str(result.data)
    assert "[REDACTED]" in str(result.data)
