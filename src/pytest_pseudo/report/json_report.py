"""Machine-readable JSON report (stable schema, also meant for coding agents)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import __version__
from ..classify import FunctionResult, Verdict
from . import Summary

SCHEMA_VERSION = 1


def _function(result: FunctionResult) -> dict[str, Any]:
    t = result.target
    return {
        "path": t.relpath,
        "function": t.qualname,
        "line": t.lineno,
        "verdict": result.verdict.value,
        "finding": result.is_finding,
        "new": result.is_finding and result.new,
        "fingerprint": t.fingerprint,
        "message": result.message,
        "hint": result.hint,
        "tests": result.tests,
        "mutants": [
            {"body": m.mutant.code, "description": m.mutant.description, "status": m.status.value}
            for m in result.mutants
        ],
        "reason": result.reason,
    }


def build(summary: Summary) -> dict[str, Any]:
    return {
        "tool": "pytest-pseudo",
        "version": __version__,
        "schema": SCHEMA_VERSION,
        "summary": {
            "functions": len(summary.results),
            **{v.value: summary.count(v) for v in Verdict},
            "findings": len(summary.findings),
            "new_findings": len(summary.new_findings),
            "tests": summary.tests_run,
            "mutant_runs": summary.mutants_run,
            "duration_s": round(summary.duration, 3),
        },
        "warnings": summary.warnings,
        "functions": [_function(r) for r in summary.results],
    }


def write(summary: Summary, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build(summary), indent=2) + "\n", encoding="utf-8")
