"""Regression tests for new-file patches and setup errors."""

import subprocess
from pathlib import Path

import pytest
from test_pipeline import FakeSandbox, context, diffs, result

from agent.verify.pipeline import Verifier


@pytest.mark.parametrize(
    "header", ["", "diff --git a/tests/test_repro.py b/tests/test_repro.py\n"]
)
def test_new_file_without_mode_header_reaches_pytest(header: str) -> None:
    """Validate and apply a new test patch with or without a Git header."""
    test = (
        header
        + "--- /dev/null\n+++ b/tests/test_repro.py\n@@ -0,0 +1 @@\n+def test_repro(): assert False\n"
    )
    fix, _ = diffs()
    sandbox = FakeSandbox([result(0)])
    Verifier(sandbox).verify(context(Path.cwd()), fix, test)
    assert sandbox.calls == [
        ["pytest", "-q", "-o", "cache_dir=/tmp/pytest_cache", "tests/test_repro.py"]
    ]


def test_git_apply_error_includes_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report the useful Git error text from a failed patch application."""
    fix, test = diffs()

    def fail(*args: object, **kwargs: object) -> Path:
        raise subprocess.CalledProcessError(
            1, ["git", "apply"], stderr=b"error: corrupt patch at line 5"
        )

    monkeypatch.setattr(Verifier, "_apply", fail)
    outcome = Verifier(FakeSandbox([])).verify(context(Path.cwd()), fix, test)
    assert "error: corrupt patch at line 5" in outcome.log_excerpt
