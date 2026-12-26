"""Unit tests for verification interpretation using an injected sandbox."""

import subprocess
from pathlib import Path

from agent.contracts import CommandResult, RunContext
from agent.verify.pipeline import Verifier


class FakeSandbox:
    """Return scripted results while recording commands submitted to verification."""

    def __init__(self, results: list[CommandResult]) -> None:
        """Store command results in call order."""
        self.results = results
        self.calls: list[list[str]] = []

    def run(self, workdir: Path, argv: list[str], timeout_s: int) -> CommandResult:
        """Return the next result without executing untrusted commands."""
        self.calls.append(argv)
        return self.results.pop(0)


def result(code: int, text: str = "") -> CommandResult:
    """Build a concise fake command result."""
    return CommandResult(exit_code=code, stdout=text, stderr="", duration_s=0)


def context(repo: Path) -> RunContext:
    """Construct a context addressing this test repository's current commit."""
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo, text=True
    ).strip()
    return RunContext(
        run_id="r", repo_path=repo, base_sha=revision, head_sha=revision, task=""
    )


def diffs() -> tuple[str, str]:
    """Return policy-valid new-test and source-fix diffs."""
    test = """diff --git a/tests/new_case.py b/tests/new_case.py
new file mode 100644
index 0000000..1111111
--- /dev/null
+++ b/tests/new_case.py
@@ -0,0 +1 @@
+def test_case(): assert True
"""
    fix = """diff --git a/src/agent/new_case.py b/src/agent/new_case.py
new file mode 100644
index 0000000..1111111
--- /dev/null
+++ b/src/agent/new_case.py
@@ -0,0 +1 @@
+VALUE = 1
"""
    return fix, test


def test_collection_error_does_not_reproduce() -> None:
    """Import and collection failures are rejected as reproduction evidence."""
    fake = FakeSandbox([result(2, "ERROR collecting tests/new_case.py ImportError")])
    verifier = Verifier(fake)
    fix, test = diffs()
    outcome = verifier.verify(context(Path.cwd()), fix, test)
    assert not outcome.reproduced


def test_baseline_failure_prevents_verification() -> None:
    """A failure on head remains visible even when candidate checks pass."""
    results = [result(1, "FAILED tests/new_case.py::test_case - AssertionError")]
    results += [result(0)] * 3
    results += [result(1, "old failure"), result(0), result(0), result(0)]
    results += [result(0)] * 4
    fake = FakeSandbox(results)
    verifier = Verifier(fake)
    fix, test = diffs()
    outcome = verifier.verify(context(Path.cwd()), fix, test)
    assert outcome.reproduced and outcome.target_passed
    assert not outcome.suite_passed and not outcome.lint_passed
    assert (
        fake.calls.count(
            ["pytest", "-q", "-o", "cache_dir=/tmp/pytest_cache", "tests/new_case.py"]
        )
        == 4
    )
