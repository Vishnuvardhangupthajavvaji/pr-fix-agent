"""Restrict repository paths and load the base revision's exclusions."""

import os
import re
import subprocess
from pathlib import Path, PurePosixPath, PureWindowsPath

import pathspec


def environment() -> dict[str, str]:
    """Return the minimal environment needed to locate system executables."""
    return {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}


def exclusions(repo: Path, base_sha: str) -> str:
    """Load exclusions from base_sha; raise if git cannot load them."""
    if not re.fullmatch(r"[0-9a-fA-F]{7,64}", base_sha):
        raise ValueError("invalid base revision")
    result = subprocess.run(
        ["git", "show", f"{base_sha}:.aiexclude"],
        cwd=repo,
        env=environment(),
        shell=False,
        timeout=30,
        capture_output=True,
        check=True,
    )
    return result.stdout.decode("utf-8")


def resolve_path(repo: Path, name: str, patterns: str) -> Path:
    """Resolve a relative path beneath repo, rejecting escapes and exclusions."""
    posix = PurePosixPath(name.replace("\\", "/"))
    if (
        not name
        or posix.is_absolute()
        or PureWindowsPath(name).is_absolute()
        or ".." in posix.parts
        or PureWindowsPath(name).drive
    ):
        raise ValueError("path is not a safe relative path")
    root = repo.resolve()
    path = root.joinpath(*posix.parts)
    if not path.resolve().is_relative_to(root):
        raise ValueError("path escapes repository")
    if any(item.is_symlink() for item in (path, *path.parents) if item != root.parent):
        raise ValueError("symlinks are not allowed")
    spec = pathspec.PathSpec.from_lines("gitwildmatch", patterns.splitlines())
    if spec.match_file(posix.as_posix()) or spec.match_file(posix.as_posix() + "/"):
        raise ValueError("path is excluded")
    return path
