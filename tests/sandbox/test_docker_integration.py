"""Docker integration checks; run only with ``pytest -m docker``."""

import shutil
from pathlib import Path

import pytest

from agent.sandbox.docker import DockerSandbox

pytestmark = pytest.mark.docker


@pytest.fixture
def sandbox() -> DockerSandbox:
    """Provide the locally built integration image or skip without Docker."""
    if shutil.which("docker") is None:
        pytest.skip("Docker CLI is unavailable")
    import subprocess

    image = subprocess.run(
        ["docker", "image", "inspect", "pr-fix-sandbox:latest"],
        shell=False,
        capture_output=True,
        check=False,
    )
    if image.returncode != 0:
        pytest.skip("Docker daemon or pr-fix-sandbox:latest image is unavailable")
    return DockerSandbox("pr-fix-sandbox:latest")


def test_network_is_disabled(sandbox: DockerSandbox, tmp_path: Path) -> None:
    """Containers cannot resolve or contact an external host."""
    result = sandbox.run(
        tmp_path,
        ["python", "-c", "import socket; socket.gethostbyname('example.com')"],
        10,
    )
    assert result.exit_code != 0


def test_root_is_read_only(sandbox: DockerSandbox, tmp_path: Path) -> None:
    """Writes outside the tmpfs fail."""
    result = sandbox.run(
        tmp_path, ["python", "-c", "open('/proof', 'w').write('x')"], 10
    )
    assert result.exit_code != 0


def test_secrets_are_absent(
    sandbox: DockerSandbox, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Host environment values are not inherited by the container."""
    monkeypatch.setenv("PR_FIX_INTEGRATION_SECRET", "must-not-appear")
    result = sandbox.run(
        tmp_path,
        [
            "python",
            "-c",
            "import os; assert 'PR_FIX_INTEGRATION_SECRET' not in os.environ",
        ],
        10,
    )
    assert result.exit_code == 0


def test_timeout_kills_container(sandbox: DockerSandbox, tmp_path: Path) -> None:
    """Timed-out work is killed instead of being left running."""
    result = sandbox.run(tmp_path, ["python", "-c", "import time; time.sleep(30)"], 1)
    assert result.timed_out
