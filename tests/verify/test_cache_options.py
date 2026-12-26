"""Tests for verification commands on a read-only worktree."""

from pathlib import Path

from test_pipeline import FakeSandbox, result

from agent.verify.pipeline import Verifier


def test_commands_place_caches_outside_worktree(tmp_path: Path) -> None:
    """Run target and quality gates with writable or disabled caches."""
    sandbox = FakeSandbox([result(0) for _ in range(5)])
    verifier = Verifier(sandbox)
    verifier._run_target(tmp_path, ["tests/test_repro.py"])
    verifier._quality_gates(tmp_path)
    assert sandbox.calls == [
        ["pytest", "-q", "-o", "cache_dir=/tmp/pytest_cache", "tests/test_repro.py"],
        ["pytest", "-q", "-o", "cache_dir=/tmp/pytest_cache"],
        ["ruff", "check", "--no-cache", "--ignore", "EXE002", "."],
        ["ruff", "format", "--check", "--no-cache", "."],
        ["mypy", "--cache-dir", "/tmp/mypy_cache", "src"],
    ]
