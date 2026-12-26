from pathlib import Path

import pytest

from agent.policy.paths import resolve_path


def test_traversal_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        resolve_path(tmp_path, "../outside", "")
