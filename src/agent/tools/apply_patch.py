"""Apply a policy-checked git patch."""

import subprocess

from pydantic import BaseModel, ConfigDict, Field

from agent.contracts import RunContext
from agent.policy.patch import validate_patch
from agent.policy.paths import environment, exclusions


class PatchArgs(BaseModel):
    """Patch data and its intended kind."""

    model_config = ConfigDict(extra="forbid")
    diff: str = Field(max_length=60000)
    kind: str


def execute(ctx: RunContext, args: PatchArgs, deny: list[str]) -> dict[str, object]:
    """Check the patch, then apply it; raise on git or policy failure."""
    validate_patch(
        ctx.repo_path,
        args.diff,
        args.kind,
        exclusions(ctx.repo_path, ctx.base_sha),
        deny,
    )
    for argv in (["git", "apply", "--check", "-"], ["git", "apply", "-"]):
        subprocess.run(
            argv,
            input=args.diff.encode(),
            cwd=ctx.repo_path,
            env=environment(),
            shell=False,
            timeout=30,
            capture_output=True,
            check=True,
        )
    return {"applied": True}
