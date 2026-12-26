"""Offline-testable command line interface for PR-Fix runs."""

import argparse
import os
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

from agent.contracts import RunContext, RunReport
from agent.github.publisher import GitHubHttpClient, load_report, publish_report
from agent.llm.gemini import GeminiClient
from agent.orchestrator.budget import Budget
from agent.orchestrator.machine import Orchestrator
from agent.orchestrator.store import JsonRunStore
from agent.sandbox.docker import DockerSandbox
from agent.tools.gateway import Gateway
from agent.verify.pipeline import Verifier


def build_parser() -> argparse.ArgumentParser:
    """Build the analyze and publish command parser."""
    parser = argparse.ArgumentParser(prog="pr-fix")
    subcommands = parser.add_subparsers(dest="command", required=True)
    analyze = subcommands.add_parser("analyze")
    analyze.add_argument("--repo", type=Path, required=True)
    analyze.add_argument("--base-sha", required=True)
    analyze.add_argument("--head-sha", required=True)
    analyze.add_argument("--task", required=True)
    analyze.add_argument("--output", type=Path, required=True)
    analyze.add_argument("--run-id", default=None)
    analyze.add_argument("--image", default="pr-fix-sandbox")
    analyze.add_argument("--skills", type=Path, default=Path("skills.yaml"))
    publish = subcommands.add_parser("publish")
    publish.add_argument("--artifact", type=Path, required=True)
    publish.add_argument("--owner", required=True)
    publish.add_argument("--repo", required=True)
    publish.add_argument("--pr-number", type=int, required=True)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    orchestrator_factory: Callable[[Path, Path, str], Orchestrator] | None = None,
    publisher_factory: Callable[[str], GitHubHttpClient] = GitHubHttpClient,
) -> int:
    """Execute a parsed command and return a shell-compatible status code."""
    args = build_parser().parse_args(argv)
    if args.command == "analyze":
        factory = orchestrator_factory or _orchestrator
        report = factory(args.repo, args.skills, args.image).run(
            RunContext(
                run_id=args.run_id or uuid.uuid4().hex,
                repo_path=args.repo,
                base_sha=args.base_sha,
                head_sha=args.head_sha,
                task=args.task,
            )
        )
        _write_report(args.output, report)
        return 0
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required")
    publish_report(
        publisher_factory(token),
        load_report(str(args.artifact)),
        args.owner,
        args.repo,
        args.pr_number,
    )
    return 0


def _orchestrator(repo: Path, skills: Path, image: str) -> Orchestrator:
    """Wire production analysis collaborators using one constrained sandbox."""
    sandbox = DockerSandbox(image)
    gateway = Gateway(sandbox, skills)
    return Orchestrator(
        GeminiClient(),
        Verifier(sandbox),
        JsonRunStore(repo / ".pr-fix-runs"),
        Budget(
            prices={
                "gemini-3.5-flash-lite": (0.0, 0.0),
                "gemini-3.8-flash": (0.0, 0.0),
                "gemini-4-hydrogen": (0.0, 0.0),
            }
        ),
        gateway=gateway,
    )


def _write_report(path: Path, report: RunReport) -> None:
    """Write the validated report artifact for the isolated publish job."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
