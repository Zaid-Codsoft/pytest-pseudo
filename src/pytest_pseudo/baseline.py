"""Baseline file: record known findings so CI fails only on new ones."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from .classify import FunctionResult

BASELINE_VERSION = 1


class BaselineError(Exception):
    """Raised for an unreadable baseline file."""


def load(path: Path) -> set[str]:
    """Fingerprints in a baseline file; empty when the file does not exist."""
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BaselineError(f"cannot read baseline {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("version") != BASELINE_VERSION:
        raise BaselineError(f"{path} is not a pytest-pseudo baseline (version {BASELINE_VERSION})")
    findings = data.get("findings", [])
    if not isinstance(findings, list):
        raise BaselineError(f"{path}: 'findings' must be a list")
    return {item["fingerprint"] for item in findings if isinstance(item, dict) and "fingerprint" in item}


def mark_new(results: Iterable[FunctionResult], known: set[str]) -> None:
    """Set ``new`` on each result: False when its fingerprint is in the baseline."""
    for result in results:
        result.new = result.target.fingerprint not in known


def write(path: Path, results: Iterable[FunctionResult]) -> int:
    """Write every current finding to the baseline; return how many were written."""
    entries = sorted(
        (
            {
                "fingerprint": r.target.fingerprint,
                "path": r.target.relpath,
                "function": r.target.qualname,
                "verdict": r.verdict.value,
            }
            for r in results
            if r.is_finding
        ),
        key=lambda e: (e["path"], e["function"]),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"version": BASELINE_VERSION, "findings": entries}, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(entries)
