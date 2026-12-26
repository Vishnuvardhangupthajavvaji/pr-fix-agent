"""Tests for offline CLI argument handling."""

import json

from agent.cli.main import main
from agent.contracts import RunReport, RunState


class FakeOrchestrator:
    """Return a deterministic report and preserve the run context."""

    def __init__(self) -> None:
        self.context = None

    def run(self, context: object) -> RunReport:
        """Return a report matching the supplied context."""
        self.context = context
        return RunReport(
            run_id=context.run_id,
            state=RunState.FAILED,
            base_sha=context.base_sha,
            head_sha=context.head_sha,
            summary="done",
        )


class FakePublisher:
    """Provide the minimal client methods expected by publish_report."""

    def __init__(self) -> None:
        self.created = False

    def pull_request(self, owner: str, repo: str, number: int) -> dict[str, object]:
        """Return a matching PR head."""
        return {"head": {"sha": "head"}}

    def issue_comments(
        self, owner: str, repo: str, number: int
    ) -> list[dict[str, object]]:
        """Return no existing marker comments."""
        return []

    def create_comment(
        self, owner: str, repo: str, number: int, body: str
    ) -> dict[str, object]:
        """Record publication."""
        self.created = True
        return {"id": 1}

    def update_comment(
        self, owner: str, repo: str, comment_id: int, body: str
    ) -> dict[str, object]:
        """Not used by this test."""
        raise AssertionError("unexpected update")


def test_analyze_writes_a_report_artifact(tmp_path) -> None:
    """Parse analysis arguments and persist the mocked orchestrator report."""
    orchestrator = FakeOrchestrator()
    output = tmp_path / "report.json"

    exit_code = main(
        [
            "analyze",
            "--repo",
            str(tmp_path),
            "--base-sha",
            "base",
            "--head-sha",
            "head",
            "--task",
            "repair",
            "--output",
            str(output),
            "--run-id",
            "run-1",
        ],
        orchestrator_factory=lambda repo, skills, image: orchestrator,
    )

    assert exit_code == 0
    assert json.loads(output.read_text(encoding="utf-8"))["run_id"] == "run-1"


def test_publish_parses_artifact_and_pr_arguments(monkeypatch, tmp_path) -> None:
    """Parse publish arguments and send the artifact to the injected client."""
    artifact = tmp_path / "report.json"
    artifact.write_text(
        RunReport(
            run_id="run-1",
            state=RunState.FAILED,
            base_sha="base",
            head_sha="head",
            summary="done",
        ).model_dump_json(),
        encoding="utf-8",
    )
    client = FakePublisher()
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")

    exit_code = main(
        [
            "publish",
            "--artifact",
            str(artifact),
            "--owner",
            "octo",
            "--repo",
            "repo",
            "--pr-number",
            "7",
        ],
        publisher_factory=lambda token: client,
    )

    assert exit_code == 0
    assert client.created
