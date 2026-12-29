"""Plain-text report for the terminal, with colour when the output is a TTY."""

from __future__ import annotations

import os
import sys
from typing import TextIO

from ..classify import FunctionResult, Verdict
from . import Summary

_COLOURS = {
    Verdict.PSEUDO: "\033[31m",
    Verdict.PARTIAL: "\033[33m",
    Verdict.ERROR: "\033[35m",
    Verdict.NOT_COVERED: "\033[90m",
    Verdict.SKIPPED: "\033[90m",
    Verdict.TESTED: "\033[32m",
}
_RESET = "\033[0m"
_LABELS = {
    Verdict.PSEUDO: "PSEUDO",
    Verdict.PARTIAL: "PARTIAL",
    Verdict.ERROR: "ERROR",
    Verdict.NOT_COVERED: "UNCOVERED",
    Verdict.SKIPPED: "SKIPPED",
    Verdict.TESTED: "OK",
}
_ORDER = [
    Verdict.PSEUDO,
    Verdict.PARTIAL,
    Verdict.ERROR,
    Verdict.NOT_COVERED,
    Verdict.SKIPPED,
    Verdict.TESTED,
]


def use_colour(stream: TextIO, forced: bool | None) -> bool:
    """Colour on a TTY unless NO_COLOR is set; ``forced`` wins when given."""
    if forced is not None:
        return forced
    if os.environ.get("NO_COLOR"):
        return False
    return bool(getattr(stream, "isatty", lambda: False)())


def _line(result: FunctionResult, colour: bool, width: int) -> str:
    label = _LABELS[result.verdict]
    label = f"{_COLOURS[result.verdict]}{label:<9}{_RESET}" if colour else f"{label:<9}"
    where = f"{result.target.relpath}:{result.target.lineno}"
    known = "" if result.new or not result.is_finding else "  (in baseline)"
    return f"  {label} {where:<{width}}  {result.message}{known}"


def render(summary: Summary, *, verbose: bool = False, colour: bool = False) -> str:
    """Build the report text."""
    lines = [
        f"pytest-pseudo  {len(summary.results)} function(s), {summary.tests_run} test(s), "
        f"{summary.mutants_run} mutant run(s), {summary.duration:.1f}s",
        "",
    ]
    shown = [
        r
        for verdict in _ORDER
        for r in summary.results
        if r.verdict is verdict and (verbose or verdict not in (Verdict.TESTED, Verdict.SKIPPED))
    ]
    width = max((len(f"{r.target.relpath}:{r.target.lineno}") for r in shown), default=0)
    lines.extend(_line(r, colour, width) for r in shown)
    tested = summary.count(Verdict.TESTED)
    skipped = summary.count(Verdict.SKIPPED)
    if not verbose and (tested or skipped):
        lines.append(f"  OK        {tested} function(s) tested" + (f", {skipped} skipped" if skipped else ""))
    for warning in summary.warnings:
        lines.append(f"  warning: {warning}")
    new = len(summary.new_findings)
    known = len(summary.findings) - new
    lines.append("")
    lines.append(f"{new} new finding(s)" + (f", {known} in baseline" if known else "") + ".")
    for result in summary.new_findings:
        lines.append(f"  fix {result.target.qualname}: {result.hint}")
    return "\n".join(lines)


def write(summary: Summary, *, verbose: bool, colour: bool | None, stream: TextIO | None = None) -> None:
    out = stream or sys.stdout
    out.write(render(summary, verbose=verbose, colour=use_colour(out, colour)) + "\n")
