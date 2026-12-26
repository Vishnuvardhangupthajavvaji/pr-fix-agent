"""Regression tests for applying model-generated patch hunks."""

from pathlib import Path

from test_pipeline import FakeSandbox

from agent.verify.pipeline import Verifier


def test_apply_recounts_hunk_and_adds_final_newline(tmp_path: Path) -> None:
    """Apply a four-line file whose hunk declares five and lacks a final newline."""
    patch = (
        "diff --git a/test_repro.py b/test_repro.py\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        "+++ b/test_repro.py\n"
        "@@ -0,0 +1,5 @@\n"
        "+def test_repro():\n"
        "+    value = 1\n"
        "+    assert value == 1\n"
        "+    assert True"
    )
    Verifier(FakeSandbox([]))._apply(tmp_path, patch)
    assert (tmp_path / "test_repro.py").read_text(encoding="utf-8") == (
        "def test_repro():\n    value = 1\n    assert value == 1\n    assert True\n"
    )
