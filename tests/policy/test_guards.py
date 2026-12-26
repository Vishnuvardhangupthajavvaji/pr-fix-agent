from pathlib import Path

import pytest

from agent.policy.patch import validate_patch
from agent.policy.paths import resolve_path
from agent.policy.redact import redact


def test_excluded(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        resolve_path(tmp_path, "private.txt", "private.txt")


def test_symlink_escape(tmp_path: Path) -> None:
    link = tmp_path / "link"
    try:
        link.symlink_to(tmp_path.parent, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ValueError):
        resolve_path(tmp_path, "link/file", "")


def test_redaction() -> None:
    assert "abc123" not in redact("token=abc123")
    assert "secretstuff" not in redact(
        "-----BEGIN PRIVATE KEY-----secretstuff-----END PRIVATE KEY-----"
    )


def test_forbidden_write(tmp_path: Path) -> None:
    diff = "diff --git a/AGENTS.md b/AGENTS.md\n--- a/AGENTS.md\n+++ b/AGENTS.md\n@@ -1 +1 @@\n-a\n+b\n"
    with pytest.raises(ValueError):
        validate_patch(tmp_path, diff, "fix", "", ["AGENTS.md"])


def test_oversized_patch(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        validate_patch(tmp_path, "x" * 60001, "fix", "", [])


def test_rename_cannot_hide_test_edit(tmp_path: Path) -> None:
    diff = "diff --git a/src/a b/tests/a\nsimilarity index 100%\nrename from src/a\nrename to tests/a\n"
    with pytest.raises(ValueError):
        validate_patch(tmp_path, diff, "fix", "", [])
