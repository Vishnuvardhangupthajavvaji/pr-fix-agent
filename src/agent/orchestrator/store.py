"""Durable JSON run-report store."""

import json
from pathlib import Path

from agent.contracts import RunReport


class JsonRunStore:
    """Persist one validated RunReport per JSON file."""

    def __init__(self, directory: Path) -> None:
        """Use directory as the report location, creating it when needed."""
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def save(self, report: RunReport) -> None:
        """Atomically save a report. Raises OSError for filesystem failures."""
        target = self.directory / f"{report.run_id}.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        temporary.replace(target)

    def load(self, run_id: str) -> RunReport | None:
        """Load a report, or return None when no run has been stored."""
        target = self.directory / f"{run_id}.json"
        if not target.is_file():
            return None
        return RunReport.model_validate(json.loads(target.read_text(encoding="utf-8")))
