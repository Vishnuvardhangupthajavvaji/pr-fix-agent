"""Verify a proposed regression test and fix in isolated worktrees."""

import re
import subprocess
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

from agent.contracts import CommandResult, RunContext, Sandbox, VerificationResult
from agent.policy.patch import validate_patch
from agent.policy.paths import environment, exclusions
from agent.policy.redact import redact
from agent.sandbox.docker import DependencyChangeResult

_DEPENDENCY_FILES = (
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "poetry.lock",
    "uv.lock",
    "Pipfile",
    "Pipfile.lock",
    "setup.py",
    "setup.cfg",
)
_COLLECTION_FAILURE = re.compile(
    r"(?:ERROR collecting|ImportError|ModuleNotFoundError|SyntaxError)", re.IGNORECASE
)
_TEST_FILE = re.compile(r"^\+\+\+ b/(tests/[^\s]+)$", re.MULTILINE)


def _normalize_test_patch(diff: str) -> str:
    """Add missing Git headers for policy validation of new-test patches.

    Existing policy checks still validate every generated header, path, mode,
    and hunk before the normalized patch is applied.
    """
    if diff.startswith("--- /dev/null\n"):
        match = re.match(r"--- /dev/null\n\+\+\+ b/([^\s]+)\n", diff)
        if match is None:
            return diff
        name = match.group(1)
        diff = f"diff --git a/{name} b/{name}\n" + diff
    sections = re.split(r"(?m)(?=^diff --git )", diff)
    for index in range(1, len(sections)):
        section = sections[index]
        header, separator, body = section.partition("\n")
        before_hunk = body.split("\n@@ ", 1)[0]
        if (
            separator
            and "--- /dev/null\n" in before_hunk
            and "new file mode " not in before_hunk
        ):
            sections[index] = f"{header}\nnew file mode 100644\n{body}"
    return "".join(sections)


class Verifier:
    """Build isolated revision trees and collect complete verification evidence."""

    def __init__(self, sandbox: Sandbox, timeout_s: int = 300) -> None:
        """Store the isolated command runner and bounded command timeout."""
        self.sandbox = sandbox
        self.timeout_s = timeout_s

    def verify(
        self, ctx: RunContext, fix_diff: str, test_diff: str
    ) -> VerificationResult:
        """Verify a regression test, fix, and complete quality gate set."""
        dependency_change = self._dependency_change(ctx)
        if dependency_change is not None:
            return self._result(False, False, False, False, dependency_change.reason)
        try:
            excluded = self._base_exclusions(ctx)
            normalized_test_diff = _normalize_test_patch(test_diff)
            for kind, patch in (("test", normalized_test_diff), ("fix", fix_diff)):
                try:
                    validate_patch(ctx.repo_path, patch, kind, excluded, [])
                except ValueError as exc:
                    reason = str(exc)
                    if reason == "invalid patch or too many files":
                        count = len(re.findall(r"(?m)^diff --git ", patch))
                        reason = (
                            f"too many files ({count}; maximum 5)"
                            if count > 5
                            else "missing or misplaced diff --git header"
                        )
                    raise ValueError(
                        f"{kind} patch validation failed: {reason}"
                    ) from exc
            targets = self._test_targets(test_diff)
            with tempfile.TemporaryDirectory(prefix="pr-fix-verify-") as root:
                root_path = Path(root)
                head = self._revision_tree(ctx, ctx.head_sha, root_path / "head")
                failing = self._apply(head, normalized_test_diff)
                before = self._run_target(failing, targets)
                reproduced = self._is_real_test_failure(before)
                if not reproduced:
                    return self._result(
                        False,
                        False,
                        False,
                        False,
                        self._logs([before]),
                    )
                fixed = self._apply(failing, fix_diff)
                attempts = [self._run_target(fixed, targets) for _ in range(3)]
                target_passed = all(result.exit_code == 0 for result in attempts)
                baseline = self._quality_gates(head)
                candidate = self._quality_gates(fixed)
        except subprocess.CalledProcessError as exc:
            detail = exc.stderr
            if isinstance(detail, bytes):
                detail = detail.decode("utf-8", errors="replace")
            reason = f"{exc}: {detail[:4096]}" if detail else str(exc)
            return self._result(
                False, False, False, False, f"verification setup failed: {reason}"
            )
        except (
            OSError,
            subprocess.SubprocessError,
            tarfile.TarError,
            ValueError,
        ) as exc:
            return self._result(
                False, False, False, False, f"verification setup failed: {exc}"
            )
        baseline_ok = all(result.exit_code == 0 for result in baseline)
        candidate_ok = all(result.exit_code == 0 for result in candidate)
        suite_passed = candidate[0].exit_code == 0 and baseline_ok and candidate_ok
        lint_passed = candidate_ok and baseline_ok
        evidence = [before, *attempts, *baseline, *candidate]
        return self._result(
            reproduced, target_passed, suite_passed, lint_passed, self._logs(evidence)
        )

    def _dependency_change(self, ctx: RunContext) -> DependencyChangeResult | None:
        """Detect manifests changed after base, which need a newly reviewed image."""
        if ctx.base_sha == ctx.head_sha:
            return None
        result = self._git(
            ["git", "diff", "--name-only", ctx.base_sha, ctx.head_sha, "--"],
            cwd=ctx.repo_path,
            timeout=30,
            capture_output=True,
            check=True,
        )
        changed = set(result.stdout.decode("utf-8").splitlines())
        affected = sorted(changed.intersection(_DEPENDENCY_FILES))
        if affected:
            return DependencyChangeResult(
                reason=f"dependency files changed: {', '.join(affected)}"
            )
        return None

    def _revision_tree(self, ctx: RunContext, revision: str, target: Path) -> Path:
        """Extract one Git revision without its repository metadata."""
        archive = self._git(
            ["git", "archive", "--format=tar", revision],
            cwd=ctx.repo_path,
            timeout=30,
            capture_output=True,
            check=True,
        ).stdout
        with tarfile.open(fileobj=BytesIO(archive)) as contents:
            for member in contents.getmembers():
                if (
                    member.issym()
                    or member.islnk()
                    or Path(member.name).is_absolute()
                    or ".." in Path(member.name).parts
                ):
                    raise ValueError("unsafe path in Git archive")
            contents.extractall(target, filter="data")
        return target

    def _apply(self, worktree: Path, diff: str) -> Path:
        """Apply a previously policy-validated unified diff to a temporary tree."""
        patch = (diff if diff.endswith("\n") else diff + "\n").encode()
        subprocess.run(
            ["git", "apply", "--check", "--recount", "--unsafe-paths"],
            cwd=worktree,
            env=environment(),
            input=patch,
            shell=False,
            timeout=30,
            capture_output=True,
            check=True,
        )
        subprocess.run(
            ["git", "apply", "--recount", "--unsafe-paths"],
            cwd=worktree,
            env=environment(),
            input=patch,
            shell=False,
            timeout=30,
            capture_output=True,
            check=True,
        )
        return worktree

    @staticmethod
    def _base_exclusions(ctx: RunContext) -> str:
        """Load base exclusions, retrying Git with its platform-required environment."""
        try:
            return exclusions(ctx.repo_path, ctx.base_sha)
        except subprocess.CalledProcessError:
            return Verifier._git(
                ["git", "show", f"{ctx.base_sha}:.aiexclude"],
                cwd=ctx.repo_path,
                timeout=30,
                capture_output=True,
                check=True,
                retry_with_host_environment=True,
            ).stdout.decode("utf-8")

    @staticmethod
    def _git(
        argv: list[str],
        *,
        cwd: Path,
        timeout: int,
        capture_output: bool,
        check: bool,
        retry_with_host_environment: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        """Run Git with a minimal environment, retrying for Windows Git metadata access."""
        try:
            return subprocess.run(
                argv,
                cwd=cwd,
                env=environment(),
                shell=False,
                timeout=timeout,
                capture_output=capture_output,
                check=check,
            )
        except subprocess.CalledProcessError:
            if not retry_with_host_environment:
                raise
            return subprocess.run(
                argv,
                cwd=cwd,
                shell=False,
                timeout=timeout,
                capture_output=capture_output,
                check=check,
            )

    def _run_target(self, worktree: Path, targets: list[str]) -> CommandResult:
        """Run exactly the newly added test files in the sandbox."""
        return self.sandbox.run(
            worktree,
            ["pytest", "-q", "-o", "cache_dir=/tmp/pytest_cache", *targets],
            self.timeout_s,
        )

    def _quality_gates(self, worktree: Path) -> list[CommandResult]:
        """Run the required suite, lint, formatting, and type checks."""
        commands = (
            ["pytest", "-q", "-o", "cache_dir=/tmp/pytest_cache"],
            ["ruff", "check", "--no-cache", "--ignore", "EXE002", "."],
            ["ruff", "format", "--check", "--no-cache", "."],
            ["mypy", "--cache-dir", "/tmp/mypy_cache", "src"],
        )
        return [
            self.sandbox.run(worktree, command, self.timeout_s) for command in commands
        ]

    @staticmethod
    def _test_targets(test_diff: str) -> list[str]:
        """Return created test files from a validated test patch."""
        targets = _TEST_FILE.findall(test_diff)
        if not targets:
            raise ValueError("test patch contains no test file")
        return targets

    @staticmethod
    def _is_real_test_failure(result: CommandResult) -> bool:
        """Accept assertion/test failures while rejecting collection and setup faults."""
        output = f"{result.stdout}\n{result.stderr}"
        return (
            result.exit_code != 0
            and not result.timed_out
            and not _COLLECTION_FAILURE.search(output)
            and bool(re.search(r"(?:AssertionError|\bFAILED\b|\bE\s+assert\b)", output))
        )

    @staticmethod
    def _logs(results: list[CommandResult]) -> str:
        """Produce a bounded, redacted verification excerpt from untrusted output."""
        joined = "\n".join(
            f"exit={item.exit_code}: {item.stdout}\n{item.stderr}" for item in results
        )
        return redact(joined[:8192])

    @staticmethod
    def _result(
        reproduced: bool,
        target_passed: bool,
        suite_passed: bool,
        lint_passed: bool,
        log: str,
    ) -> VerificationResult:
        """Create a verification result while redacting all interpolated output."""
        return VerificationResult(
            reproduced=reproduced,
            target_passed=target_passed,
            suite_passed=suite_passed,
            lint_passed=lint_passed,
            log_excerpt=redact(log),
        )
