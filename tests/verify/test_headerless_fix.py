"""Tests for policy validation of standard unified source patches."""

from pathlib import Path

import pytest
from test_pipeline import FakeSandbox

from agent.policy.patch import validate_patch
from agent.verify.pipeline import Verifier


def test_headerless_source_patch_validates_and_applies(tmp_path: Path) -> None:
    """Accept and apply a modified-file diff without a Git header."""
    source = tmp_path / "module.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    diff = "--- a/module.py\n+++ b/module.py\n@@ -1 +1 @@\n-VALUE = 1\n+VALUE = 2\n"
    validate_patch(tmp_path, diff, "fix", "", [])
    Verifier(FakeSandbox([]))._apply(tmp_path, diff)
    assert source.read_text(encoding="utf-8") == "VALUE = 2\n"


@pytest.mark.parametrize(
    "path", ["../escape.py", "tests/test_existing.py", "private.py"]
)
def test_headerless_patch_respects_policy(tmp_path: Path, path: str) -> None:
    """Reject escaping, test-file, and excluded source paths."""
    diff = f"--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-old\n+new\n"
    with pytest.raises(ValueError):
        validate_patch(tmp_path, diff, "fix", "private.py", [])
