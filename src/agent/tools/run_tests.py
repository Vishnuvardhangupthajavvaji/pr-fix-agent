"""Run approved commands using an injected sandbox."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from agent.contracts import RunContext, Sandbox


class TestArgs(BaseModel):
    """Approved suite and optional target node."""

    model_config = ConfigDict(extra="forbid")
    suite: Literal["target", "all", "lint", "format", "types"]
    node_id: str | None = Field(default=None, pattern=r"^tests/[A-Za-z0-9_./:-]+$")


class RunTests:
    """Execute allowed test commands using a supplied sandbox."""

    def __init__(self, sandbox: Sandbox, commands: dict[str, list[str]]) -> None:
        """Store the sandbox and allow-listed command templates."""
        self.sandbox = sandbox
        self.commands = commands

    def execute(self, ctx: RunContext, args: TestArgs) -> dict[str, object]:
        """Delegate an argv-only command to the sandbox; reject invalid targets."""
        if args.suite == "target" and (
            not args.node_id or ".." in args.node_id.split("/")
        ):
            raise ValueError("target requires a safe node_id")
        argv = [
            args.node_id if item == "{node_id}" and args.node_id else item
            for item in self.commands[args.suite]
        ]
        return self.sandbox.run(ctx.repo_path, argv, 300).model_dump()
