"""Tests for the line endings of the tracked files."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


@pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="needs a git checkout",
)
def test_tracked_files_have_expected_line_endings():
    """bash rejects CRLF scripts, cmd.exe expects CRLF ones; the index holds LF."""
    listing = subprocess.run(
        ["git", "-c", f"safe.directory={ROOT}", "ls-files", "--eol"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout

    wrong = []
    for line in listing.splitlines():
        info, path = line.split("\t", 1)
        index, worktree = info.split()[:2]
        if index in ("i/-text", "i/none"):
            continue
        expected = "w/crlf" if path.endswith(".bat") else "w/lf"
        if index != "i/lf" or worktree != expected:
            wrong.append((path, index, worktree))

    assert wrong == []
