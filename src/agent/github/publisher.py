"""Validated, idempotent publication of PR-Fix comments."""

import json
from collections.abc import Mapping, Sequence
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import ValidationError

from agent.contracts import RunReport
from agent.github.comment import MARKER, render_comment


class PublishError(RuntimeError):
    """Raised when a report cannot safely be published."""


class GitHubClient(Protocol):
    """Minimal GitHub API surface needed to upsert a PR comment."""

    def pull_request(self, owner: str, repo: str, number: int) -> Mapping[str, Any]: ...

    def issue_comments(
        self, owner: str, repo: str, number: int
    ) -> Sequence[Mapping[str, Any]]: ...

    def create_comment(
        self, owner: str, repo: str, number: int, body: str
    ) -> Mapping[str, Any]: ...

    def update_comment(
        self, owner: str, repo: str, comment_id: int, body: str
    ) -> Mapping[str, Any]: ...


class GitHubHttpClient:
    """Use urllib to call GitHub's REST API without an extra dependency."""

    def __init__(self, token: str, api_url: str = "https://api.github.com") -> None:
        """Store an access token; raise if no token was supplied."""
        if not token:
            raise ValueError("GITHUB_TOKEN is required")
        self.token = token
        self.api_url = api_url.rstrip("/")

    def pull_request(self, owner: str, repo: str, number: int) -> Mapping[str, Any]:
        """Return the current PR representation."""
        return self._request("GET", f"/repos/{owner}/{repo}/pulls/{number}")

    def issue_comments(
        self, owner: str, repo: str, number: int
    ) -> Sequence[Mapping[str, Any]]:
        """Return all comments for a pull request's backing issue."""
        response = self._request(
            "GET", f"/repos/{owner}/{repo}/issues/{number}/comments"
        )
        if not isinstance(response, list):
            raise PublishError("GitHub returned invalid comment data")
        return response

    def create_comment(
        self, owner: str, repo: str, number: int, body: str
    ) -> Mapping[str, Any]:
        """Create a PR issue comment containing body."""
        return self._request(
            "POST", f"/repos/{owner}/{repo}/issues/{number}/comments", {"body": body}
        )

    def update_comment(
        self, owner: str, repo: str, comment_id: int, body: str
    ) -> Mapping[str, Any]:
        """Update an existing issue comment containing body."""
        return self._request(
            "PATCH",
            f"/repos/{owner}/{repo}/issues/comments/{comment_id}",
            {"body": body},
        )

    def _request(
        self, method: str, path: str, payload: dict[str, str] | None = None
    ) -> Any:
        """Perform one JSON request and normalize transport failures.

        Raises:
            PublishError: If GitHub or the network rejects the request.
        """
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"{self.api_url}{path}",
            data=data,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, OSError, json.JSONDecodeError) as error:
            raise PublishError("GitHub API request failed") from error


def load_report(path: str) -> RunReport:
    """Load and validate a JSON RunReport artifact.

    Raises:
        PublishError: If the artifact is missing or invalid.
    """
    try:
        with open(path, encoding="utf-8") as artifact:
            return RunReport.model_validate_json(artifact.read())
    except (OSError, ValidationError, ValueError) as error:
        raise PublishError("invalid RunReport artifact") from error


def publish_report(
    client: GitHubClient, report: RunReport, owner: str, repo: str, number: int
) -> Mapping[str, Any]:
    """Reject stale reports and create or update the marker comment.

    Raises:
        PublishError: If report validation, PR state, or GitHub data is unsafe.
    """
    try:
        validated = RunReport.model_validate(report.model_dump())
    except ValidationError as error:
        raise PublishError("invalid RunReport artifact") from error
    current = client.pull_request(owner, repo, number)
    head = current.get("head")
    current_sha = head.get("sha") if isinstance(head, Mapping) else None
    if current_sha != validated.head_sha:
        raise PublishError("refusing to publish a stale RunReport")
    body = render_comment(validated)
    for comment in client.issue_comments(owner, repo, number):
        if str(comment.get("body", "")).startswith(MARKER):
            comment_id = comment.get("id")
            if not isinstance(comment_id, int):
                raise PublishError("GitHub marker comment has no valid id")
            return client.update_comment(owner, repo, comment_id, body)
    return client.create_comment(owner, repo, number, body)
