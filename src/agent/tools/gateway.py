"""Validate and dispatch model-visible tool calls."""

import json
import logging
import re
import subprocess
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from agent.contracts import ErrorCode, RunContext, RunState, Sandbox, ToolResult
from agent.policy.redact import redact
from agent.tools import apply_patch, git_diff, read_file, run_tests, search_code

_LOG = logging.getLogger(__name__)


def _sanitize(value: Any) -> Any:
    """Redact strings and values under credential-like keys."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, dict):
        return {
            key: "[REDACTED]"
            if re.search(r"(?i)(password|secret|token|api.?key)", str(key))
            else _sanitize(item)
            for key, item in value.items()
        }
    return value


class Gateway:
    """Dispatch tools subject to skill state and argument policies."""

    def __init__(self, sandbox: Sandbox, skills_path: Path) -> None:
        """Load the skill configuration and injected sandbox."""
        self.config: dict[str, Any] = yaml.safe_load(
            skills_path.read_text(encoding="utf-8")
        )
        self.runner = run_tests.RunTests(
            sandbox, self.config["skills"]["run_tests"]["commands"]
        )

    def run(
        self, ctx: RunContext, state: RunState, name: str, args: dict[str, Any]
    ) -> ToolResult:
        """Validate and run a tool, returning structured errors rather than exceptions."""
        skills = self.config["skills"]
        if name not in {
            "read_file",
            "search_code",
            "apply_patch",
            "run_tests",
            "git_diff",
        }:
            return ToolResult(
                ok=False, error=ErrorCode.INVALID_ARGS, message="unknown tool"
            )
        if state.value not in skills[name]["states"]:
            return ToolResult(
                ok=False,
                error=ErrorCode.INVALID_ARGS,
                message="tool not allowed in state",
            )
        try:
            if name == "git_diff":
                data = git_diff.execute(ctx, git_diff.DiffArgs.model_validate(args))
            elif name == "read_file":
                data = read_file.execute(ctx, read_file.ReadArgs.model_validate(args))
            elif name == "search_code":
                data = search_code.execute(
                    ctx, search_code.SearchArgs.model_validate(args)
                )
            elif name == "apply_patch":
                data = apply_patch.execute(
                    ctx,
                    apply_patch.PatchArgs.model_validate(args),
                    self.config["paths"]["write_deny"],
                )
            else:
                data = self.runner.execute(ctx, run_tests.TestArgs.model_validate(args))
                if data.get("timed_out"):
                    return ToolResult(
                        ok=False, error=ErrorCode.TIMEOUT, message="sandbox timed out"
                    )
            text = json.dumps(_sanitize(data), ensure_ascii=False)
            limit = self.config["defaults"]["max_output_bytes"]
            encoded = text.encode("utf-8")
            if len(encoded) > limit:
                return ToolResult(
                    ok=True,
                    data={"output": encoded[:limit].decode("utf-8", errors="ignore")},
                    truncated=True,
                )
            return ToolResult(ok=True, data=json.loads(text))
        except subprocess.TimeoutExpired:
            return ToolResult(
                ok=False, error=ErrorCode.TIMEOUT, message="tool timed out"
            )
        except ValidationError:
            return ToolResult(
                ok=False, error=ErrorCode.INVALID_ARGS, message="invalid arguments"
            )
        except ValueError:
            code = (
                ErrorCode.PATCH_REJECTED
                if name == "apply_patch"
                else ErrorCode.DENIED_PATH
            )
            return ToolResult(ok=False, error=code, message="request denied")
        except (OSError, subprocess.SubprocessError, UnicodeError):
            return ToolResult(
                ok=False,
                error=ErrorCode.UPSTREAM_ERROR,
                message="tool execution failed",
            )
        except Exception:  # noqa: BLE001 - tool boundaries must not raise to callers
            _LOG.error("tool_failure", extra={"tool": name})
            return ToolResult(
                ok=False, error=ErrorCode.SANDBOX_ERROR, message="tool execution failed"
            )
