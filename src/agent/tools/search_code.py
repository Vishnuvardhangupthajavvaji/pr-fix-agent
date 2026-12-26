"""Search repository text without invoking a shell."""

import subprocess

from pydantic import BaseModel, ConfigDict, Field

from agent.contracts import RunContext
from agent.policy.paths import environment, exclusions, resolve_path


class SearchArgs(BaseModel):
    """Arguments for a code search."""

    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=2, max_length=200)
    glob: str | None = Field(default=None, max_length=100)
    regex: bool = False
    max_results: int = Field(default=20, ge=1, le=50)


def execute(ctx: RunContext, args: SearchArgs) -> dict[str, object]:
    """Search filenames first, then validate paths before searching contents."""
    patterns = exclusions(ctx.repo_path, ctx.base_sha)
    argv = ["rg", "--files", "--hidden"]
    if args.glob:
        argv.extend(["--glob", args.glob])
    found = subprocess.run(
        argv,
        cwd=ctx.repo_path,
        env=environment(),
        shell=False,
        timeout=30,
        capture_output=True,
        text=True,
        check=False,
    )
    if found.returncode not in (0, 1):
        raise OSError("file enumeration failed")
    matches: list[str] = []
    for name in found.stdout.splitlines():
        try:
            path = resolve_path(ctx.repo_path, name, patterns)
        except ValueError:
            continue
        if path.is_symlink():
            continue
        command = ["rg", "--line-number", "--no-heading", "--color", "never"]
        if not args.regex:
            command.append("--fixed-strings")
        command.extend(["--", args.query, str(path)])
        result = subprocess.run(
            command,
            cwd=ctx.repo_path,
            env=environment(),
            shell=False,
            timeout=30,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode not in (0, 1):
            raise ValueError("search failed")
        matches.extend(result.stdout.splitlines())
        if len(matches) >= args.max_results:
            break
    return {"matches": matches[: args.max_results]}
