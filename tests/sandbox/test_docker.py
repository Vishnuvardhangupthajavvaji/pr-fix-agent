"""Unit tests for Docker command construction and cleanup."""

from pathlib import Path
from subprocess import TimeoutExpired
from unittest.mock import MagicMock, patch

from agent.sandbox.docker import DockerSandbox


def test_run_uses_hardened_argv_and_copies_without_git(tmp_path: Path) -> None:
    """Docker receives all isolation flags and never mounts repository metadata."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "source.py").write_text("x = 1", encoding="utf-8")
    process = MagicMock()
    process.communicate.return_value = (b"ok", b"")
    process.returncode = 0
    with patch("agent.sandbox.docker.subprocess.Popen", return_value=process) as popen:
        result = DockerSandbox("sandbox:test", runtime="runsc").run(
            tmp_path, ["pytest", "-q"], 10
        )
    command = popen.call_args.args[0]
    assert result.exit_code == 0
    for option in (
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        "256",
        "--memory",
        "2g",
        "--cpus",
        "2",
        "--user",
        "10001:10001",
        "--tmpfs",
        "/tmp",
        "--runtime",
        "runsc",
    ):
        assert option in command
    mount = command[command.index("--mount") + 1]
    assert "docker.sock" not in mount
    assert ".git" not in mount


def test_timeout_kills_and_confirms_container_is_gone(tmp_path: Path) -> None:
    """A timeout invokes Docker kill and checks that Docker no longer finds it."""
    process = MagicMock()
    process.communicate.side_effect = [TimeoutExpired(["docker"], 1), (b"", b"")]
    process.returncode = 137
    inspect = MagicMock(returncode=1)
    with (
        patch("agent.sandbox.docker.subprocess.Popen", return_value=process),
        patch("agent.sandbox.docker.subprocess.run", return_value=inspect) as run,
    ):
        result = DockerSandbox("sandbox:test").run(tmp_path, ["sleep", "10"], 1)
    assert result.timed_out
    assert run.call_args_list[0].args[0][:2] == ["docker", "kill"]
    assert run.call_args_list[1].args[0][:3] == ["docker", "container", "inspect"]


def test_output_is_capped_and_redacted(tmp_path: Path) -> None:
    """Untrusted container output is truncated before it reaches callers."""
    process = MagicMock()
    process.communicate.return_value = (
        b"token=ghp_abcdefghijklmnopq" + b"x" * 70000,
        b"",
    )
    process.returncode = 1
    with patch("agent.sandbox.docker.subprocess.Popen", return_value=process):
        result = DockerSandbox("sandbox:test").run(tmp_path, ["false"], 1)
    assert "ghp_abcdefghijklmnopq" not in result.stdout
    assert len(result.stdout) <= 65536
