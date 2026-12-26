from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, Field


class RunState(StrEnum):
    QUEUED = "queued"
    TRIAGE = "triage"
    REPRODUCE = "reproduce"
    PATCH = "patch"
    VERIFY = "verify"
    READY = "ready"
    PUBLISHED = "published"
    ESCALATED = "escalated"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ErrorCode(StrEnum):
    DENIED_PATH = "denied_path"
    INVALID_ARGS = "invalid_args"
    PATCH_REJECTED = "patch_rejected"
    TIMEOUT = "timeout"
    BUDGET_EXCEEDED = "budget_exceeded"
    SANDBOX_ERROR = "sandbox_error"
    UPSTREAM_ERROR = "upstream_error"


class RunContext(BaseModel):
    run_id: str
    repo_path: Path
    base_sha: str
    head_sha: str
    task: str  # untrusted text: PR body, review comment or CI log


class ToolResult(BaseModel):
    ok: bool
    data: dict[str, Any] = Field(default_factory=dict)
    error: ErrorCode | None = None
    message: str = ""
    truncated: bool = False


class Tool(Protocol):
    name: str
    description: str
    input_model: type[BaseModel]

    def run(self, ctx: RunContext, args: BaseModel) -> ToolResult: ...


class CommandResult(BaseModel):
    exit_code: int
    stdout: str
    stderr: str
    duration_s: float
    timed_out: bool = False


class Sandbox(Protocol):
    def run(self, workdir: Path, argv: list[str], timeout_s: int) -> CommandResult: ...


class VerificationResult(BaseModel):
    reproduced: bool
    target_passed: bool
    suite_passed: bool
    lint_passed: bool
    log_excerpt: str = ""

    @property
    def verified(self) -> bool:
        return all(
            (self.reproduced, self.target_passed, self.suite_passed, self.lint_passed)
        )


class Verifier(Protocol):
    def verify(
        self, ctx: RunContext, fix_diff: str, test_diff: str
    ) -> VerificationResult: ...


class RunReport(BaseModel):
    run_id: str
    state: RunState
    base_sha: str
    head_sha: str
    summary: str
    fix_diff: str | None = None
    test_diff: str | None = None
    verification: VerificationResult | None = None
    cost_usd: float = 0.0


class RunStore(Protocol):
    def save(self, report: RunReport) -> None: ...
    def load(self, run_id: str) -> RunReport | None: ...
