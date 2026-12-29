"""Changed line ranges from git."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_FALLBACK_BASES = ("origin/main", "main", "origin/master", "master")

# relpath -> changed new-side line numbers, or None when the whole file is new.
ChangedLines = dict[str, "set[int] | None"]


class GitError(Exception):
    """Raised when git is missing or a git command fails."""


def _git(root: Path, *args: str) -> str:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotePath=false", *args],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError("git is not installed or not on PATH") from exc
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise GitError(f"git {' '.join(args)} failed: {detail}")
    return proc.stdout


def _ref_exists(root: Path, ref: str) -> bool:
    try:
        _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except GitError:
        return False
    return True


def resolve_base(root: Path, base: str, *, explicit: bool) -> str:
    """Return a usable base ref; without an explicit base, try common defaults."""
    if _ref_exists(root, base):
        return base
    if not explicit:
        for candidate in _FALLBACK_BASES:
            if _ref_exists(root, candidate):
                return candidate
    raise GitError(
        f"base ref {base!r} not found. Pass one with --diff BASE "
        "(in CI, fetch full history, e.g. actions/checkout with fetch-depth: 0)"
    )


def parse_unified_diff(text: str) -> ChangedLines:
    """Parse ``git diff -U0`` output into new-side changed lines per file."""
    changed: ChangedLines = {}
    current: str | None = None
    for line in text.splitlines():
        if line.startswith("+++ "):
            target = line[4:]
            if target == "/dev/null":
                current = None
                continue
            current = target[2:] if target.startswith("b/") else target
            changed.setdefault(current, set())
            continue
        if current is None:
            continue
        match = _HUNK.match(line)
        if not match:
            continue
        start = int(match.group(1))
        count = int(match.group(2)) if match.group(2) is not None else 1
        lines = changed[current]
        assert lines is not None
        if count == 0:
            # Pure deletion after line `start`: the code around it changed.
            lines.add(max(start, 1))
            lines.add(start + 1)
        else:
            lines.update(range(start, start + count))
    return changed


def changed_lines(root: Path, base: str) -> ChangedLines:
    """Changed Python lines between the merge-base with ``base`` and the working tree.

    Includes staged and unstaged edits and untracked ``.py`` files, so a developer
    can check work before committing.
    """
    try:
        merge_base = _git(root, "merge-base", base, "HEAD").strip()
    except GitError:
        merge_base = base
    diff_text = _git(
        root,
        "diff",
        "-U0",
        "--no-color",
        "--no-ext-diff",
        "--relative",
        merge_base,
        "--",
        "*.py",
    )
    changed = parse_unified_diff(diff_text)
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "--", "*.py")
    for line in untracked.splitlines():
        rel = line.strip()
        if rel:
            changed[rel] = None
    return changed


def is_git_repo(root: Path) -> bool:
    """True when ``root`` is inside a git work tree."""
    try:
        return _git(root, "rev-parse", "--is-inside-work-tree").strip() == "true"
    except GitError:
        return False
