"""Validate patch paths, operations and size before applying changes."""

import re
import shlex
from pathlib import Path

import pathspec

from agent.policy.paths import resolve_path


def validate_patch(
    repo: Path, diff: str, kind: str, excluded: str, deny: list[str]
) -> None:
    """Reject unsafe git patches; raise ValueError for unsupported or forbidden edits."""
    if kind not in {"test", "fix"} or len(diff) > 60000:
        raise ValueError("invalid patch kind or size")
    if diff.startswith("--- a/"):
        match = re.match(r"--- a/([^\r\n\t]+)\r?\n\+\+\+ b/([^\r\n\t]+)\r?\n", diff)
        if match:
            old, new = match.groups()
            diff = f"diff --git {shlex.quote('a/' + old)} {shlex.quote('b/' + new)}\n{diff}"
    sections = re.split(r"(?m)(?=^diff --git )", diff)
    if not sections or sections[0] or len(sections) < 2 or len(sections) - 1 > 5:
        raise ValueError("invalid patch or too many files")
    spec = pathspec.PathSpec.from_lines("gitwildmatch", deny)
    changed = 0
    for section in sections[1:]:
        lines = section.splitlines()
        try:
            header = shlex.split(lines[0])
        except ValueError as exc:
            raise ValueError("invalid patch header") from exc
        if (
            len(header) != 4
            or header[:2] != ["diff", "--git"]
            or not header[2].startswith("a/")
            or not header[3].startswith("b/")
        ):
            raise ValueError("unsupported patch header")
        old, new = header[2][2:], header[3][2:]
        if old != new or any(
            line.startswith(
                (
                    "rename ",
                    "copy ",
                    "old mode ",
                    "new mode ",
                    "deleted file mode ",
                    "GIT binary patch",
                    "Binary files ",
                    "similarity index ",
                    "dissimilarity index ",
                )
            )
            for line in lines
        ):
            raise ValueError(
                "renames, deletions, binary and mode changes are forbidden"
            )
        created = any(line == "new file mode 100644" for line in lines)
        old_marker = "--- /dev/null" if created else f"--- a/{old}"
        if lines.count(old_marker) != 1 or lines.count(f"+++ b/{new}") != 1:
            raise ValueError("patch paths do not match headers")
        if (
            sum(line.startswith("--- ") for line in lines) != 1
            or sum(line.startswith("+++ ") for line in lines) != 1
        ):
            raise ValueError("unexpected patch paths")
        if any(
            line.startswith("new file mode ") and line != "new file mode 100644"
            for line in lines
        ):
            raise ValueError("invalid file mode")
        if kind == "test" and (not created or not new.startswith("tests/")):
            raise ValueError("test patches must create tests")
        if kind == "fix" and new.startswith("tests/"):
            raise ValueError("fix patches cannot change tests")
        for name in (old, new):
            path = resolve_path(repo, name, excluded)
            if spec.match_file(name) or spec.match_file(name + "/"):
                raise ValueError("write denied")
            if any(
                parent.is_symlink()
                for parent in (path, *path.parents)
                if parent != repo.parent
            ):
                raise ValueError("symlink path")
        in_hunk = False
        for line in lines:
            if line.startswith("@@ "):
                in_hunk = True
            elif in_hunk and line.startswith(("+", "-")):
                changed += 1
    if changed > 200:
        raise ValueError("too many changed lines")
