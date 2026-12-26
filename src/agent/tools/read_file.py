"""Read an allowed text file."""

from pydantic import BaseModel, ConfigDict, Field

from agent.contracts import RunContext
from agent.policy.paths import exclusions, resolve_path


class ReadArgs(BaseModel):
    """Arguments for reading a line range."""

    model_config = ConfigDict(extra="forbid")
    path: str = Field(max_length=300)
    start_line: int = Field(default=1, ge=1)
    max_lines: int = Field(default=200, ge=1, le=400)


def execute(ctx: RunContext, args: ReadArgs) -> dict[str, object]:
    """Read UTF-8 text from the repository; reject binary and excluded files."""
    path = resolve_path(
        ctx.repo_path, args.path, exclusions(ctx.repo_path, ctx.base_sha)
    )
    raw = path.read_bytes()
    if b"\0" in raw:
        raise ValueError("binary file")
    lines = raw.decode("utf-8").splitlines(keepends=True)
    return {
        "content": "".join(
            lines[args.start_line - 1 : args.start_line - 1 + args.max_lines]
        )
    }
