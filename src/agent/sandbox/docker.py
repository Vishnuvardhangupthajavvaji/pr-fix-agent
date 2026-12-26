"""Run allow-listed commands in a disposable Docker container."""

import shutil
import subprocess
import tarfile
import tempfile
import time
import uuid
from io import BytesIO
from pathlib import Path

from pydantic import BaseModel

from agent.contracts import CommandResult
from agent.policy.redact import redact

_OUTPUT_LIMIT = 64 * 1024


class DependencyChangeResult(BaseModel):
    """Describe dependency drift that requires a human-built sandbox image."""

    needs_human: bool = True
    reason: str


class DockerSandbox:
    """Execute argv commands in Docker without network, host files, or host env.

    Inputs are copied into a temporary directory and commands are run as an
    unprivileged user. Docker failures are returned as command failures.
    """

    def __init__(self, image: str, runtime: str = "runc") -> None:
        """Store the prebuilt image and selected Docker runtime."""
        if not runtime or any(character.isspace() for character in runtime):
            raise ValueError("runtime must be one Docker runtime name")
        self.image = image
        self.runtime = runtime

    def run(self, workdir: Path, argv: list[str], timeout_s: int) -> CommandResult:
        """Run argv in a copied worktree and kill its named container on timeout."""
        if not argv or timeout_s <= 0:
            raise ValueError("argv and timeout must be non-empty")
        started = time.monotonic()
        name = f"pr-fix-{uuid.uuid4().hex}"
        with tempfile.TemporaryDirectory(prefix="pr-fix-") as temporary:
            copied = Path(temporary) / "worktree"
            self._copy_worktree(workdir, copied)
            command = [
                "docker",
                "run",
                "--name",
                name,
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
                self.runtime,
                "--mount",
                f"type=bind,src={copied},dst=/work,readonly",
                "--workdir",
                "/work",
                self.image,
                *argv,
            ]
            process = subprocess.Popen(
                command,
                shell=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                stdout, stderr = process.communicate(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                self._kill_and_confirm(name)
                stdout, stderr = process.communicate()
                return CommandResult(
                    exit_code=process.returncode or 1,
                    stdout=self._cap(stdout),
                    stderr=self._cap(stderr),
                    duration_s=time.monotonic() - started,
                    timed_out=True,
                )
        return CommandResult(
            exit_code=process.returncode,
            stdout=self._cap(stdout),
            stderr=self._cap(stderr),
            duration_s=time.monotonic() - started,
        )

    @staticmethod
    def build_image(repo: Path, base_sha: str, image: str, dockerfile: Path) -> None:
        """Build image from base_sha only; raise when Git or Docker cannot build it."""
        archive = subprocess.run(
            ["git", "archive", "--format=tar", base_sha],
            cwd=repo,
            shell=False,
            timeout=30,
            capture_output=True,
            check=True,
        ).stdout
        with tempfile.TemporaryDirectory(prefix="pr-fix-image-") as temporary:
            context = Path(temporary)
            with tarfile.open(fileobj=BytesIO(archive)) as contents:
                contents.extractall(context, filter="data")
            subprocess.run(
                [
                    "docker",
                    "build",
                    "--tag",
                    image,
                    "--file",
                    str(dockerfile),
                    str(context),
                ],
                shell=False,
                timeout=600,
                capture_output=True,
                check=True,
            )

    @staticmethod
    def _copy_worktree(source: Path, destination: Path) -> None:
        """Copy source without Git metadata for the container bind mount."""
        shutil.copytree(source, destination, ignore=shutil.ignore_patterns(".git"))

    @staticmethod
    def _cap(value: bytes) -> str:
        """Decode, redact, and bound untrusted command output."""
        text = value[:_OUTPUT_LIMIT].decode("utf-8", errors="replace")
        return redact(text)

    @staticmethod
    def _kill_and_confirm(name: str) -> None:
        """Kill a timed-out container and wait until Docker no longer finds it."""
        subprocess.run(
            ["docker", "kill", name], shell=False, capture_output=True, check=False
        )
        for _ in range(20):
            inspected = subprocess.run(
                ["docker", "container", "inspect", name],
                shell=False,
                capture_output=True,
                check=False,
            )
            if inspected.returncode != 0:
                return
            time.sleep(0.05)
        raise RuntimeError("timed-out container still exists")
