"""Read a bounded, redacted Git diff for permitted repository paths."""

import re
import subprocess

from pydantic import BaseModel, ConfigDict

from agent.contracts import RunContext
from agent.policy.paths import environment, exclusions, resolve_path
from agent.policy.redact import redact

_LIMIT = 30_000


class DiffArgs(BaseModel):
    """Accept no model-controlled arguments for a PR diff."""

    model_config = ConfigDict(extra="forbid")


def execute(ctx: RunContext, args: DiffArgs) -> dict[str, object]:
    """Read the diff between context revisions, omitting excluded paths.

    Raises: ValueError for invalid revisions or unsafe output; subprocess errors
    when Git cannot read the requested revisions.
    """
    if not all(
        re.fullmatch(r"[0-9a-fA-F]{7,64}", sha) for sha in (ctx.base_sha, ctx.head_sha)
    ):
        raise ValueError("invalid revision")
    patterns = exclusions(ctx.repo_path, ctx.base_sha)
    revision_range = f"{ctx.base_sha}..{ctx.head_sha}"
    common = [
        "git",
        "--no-pager",
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
    ]
    names = (
        subprocess.run(
            [*common, "--name-only", "-z", revision_range, "--"],
            cwd=ctx.repo_path,
            env=environment(),
            shell=False,
            timeout=30,
            capture_output=True,
            check=True,
        )
        .stdout.decode("utf-8")
        .split("\0")
    )
    allowed: list[str] = []
    for name in filter(None, names):
        try:
            resolve_path(ctx.repo_path, name, patterns)
        except ValueError:
            continue
        allowed.append(f":(literal){name}")
    if not allowed:
        return {"diff": "", "truncated": False}
    result = subprocess.run(
        [*common, revision_range, "--", *allowed],
        cwd=ctx.repo_path,
        env=environment(),
        shell=False,
        timeout=30,
        capture_output=True,
        check=True,
    )
    cleaned = redact(result.stdout.decode("utf-8", errors="replace"))
    encoded = cleaned.encode("utf-8")
    return {
        "diff": encoded[:_LIMIT].decode("utf-8", errors="ignore"),
        "truncated": len(encoded) > _LIMIT,
    }
