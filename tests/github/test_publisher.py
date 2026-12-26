"""Tests for safe GitHub publication using an in-memory client."""

import pytest

from agent.contracts import RunReport, RunState
from agent.github.comment import MARKER
from agent.github.publisher import PublishError, publish_report


class FakeClient:
    """Record GitHub API calls without making network requests."""

    def __init__(
        self, head_sha: str, comments: list[dict[str, object]] | None = None
    ) -> None:
        self.head_sha = head_sha
        self.comments = comments or []
        self.created: list[str] = []
        self.updated: list[tuple[int, str]] = []

    def pull_request(self, owner: str, repo: str, number: int) -> dict[str, object]:
        """Return the configured current head."""
        return {"head": {"sha": self.head_sha}}

    def issue_comments(
        self, owner: str, repo: str, number: int
    ) -> list[dict[str, object]]:
        """Return configured issue comments."""
        return self.comments

    def create_comment(
        self, owner: str, repo: str, number: int, body: str
    ) -> dict[str, object]:
        """Record a comment creation."""
        self.created.append(body)
        return {"id": 99}

    def update_comment(
        self, owner: str, repo: str, comment_id: int, body: str
    ) -> dict[str, object]:
        """Record a comment update."""
        self.updated.append((comment_id, body))
        return {"id": comment_id}


def _report() -> RunReport:
    return RunReport(
        run_id="run-1",
        state=RunState.FAILED,
        base_sha="base",
        head_sha="head",
        summary="analysis failed",
    )


def test_publish_rejects_a_stale_head_sha() -> None:
    """Do not publish a result produced for an old pull-request revision."""
    with pytest.raises(PublishError, match="stale"):
        publish_report(FakeClient("new-head"), _report(), "octo", "repo", 1)


def test_publish_creates_a_new_marker_comment() -> None:
    """Create a marker comment when no PR-Fix comment exists."""
    client = FakeClient("head")

    publish_report(client, _report(), "octo", "repo", 1)

    assert len(client.created) == 1
    assert not client.updated
    assert client.created[0].startswith(MARKER)


def test_publish_updates_an_existing_marker_comment() -> None:
    """Update the existing PR-Fix marker comment instead of creating another."""
    client = FakeClient("head", [{"id": 42, "body": f"{MARKER}\nold"}])

    publish_report(client, _report(), "octo", "repo", 1)

    assert not client.created
    assert client.updated[0][0] == 42
