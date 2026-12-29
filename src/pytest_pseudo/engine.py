"""The pipeline: diff, targets, coverage map, mutants, verdicts, reports."""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import libcst as cst

from . import baseline, coverage_map
from .classify import FunctionResult, Verdict, classify
from .config import Settings
from .diff import GitError, changed_lines, is_git_repo, resolve_base
from .planner import Mutant, MutationError, apply_mutant, plan
from .report import Summary, json_report, sarif, terminal
from .runner import MutantJob, run_all
from .targets import Target, find_targets, iter_python_files

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2
EXIT_INTERNAL = 3

# Fixed cost of starting pytest in a subprocess, added to every mutant timeout.
_STARTUP_ALLOWANCE = 10.0
_TIMEOUT_FACTOR = 3.0


class UsageError(Exception):
    """A problem the user can fix: bad options, no git, no tests."""


@dataclass
class Outcome:
    exit_code: int
    summary: Summary | None


def collect_targets(settings: Settings) -> tuple[list[Target], list[str]]:
    """Targets under the configured paths, limited to changed lines with --diff."""
    root = settings.root
    warnings: list[str] = []
    changed: dict[str, set[int] | None] | None = None
    if settings.diff:
        if not is_git_repo(root):
            raise UsageError("--diff needs a git repository")
        try:
            base = resolve_base(root, settings.base, explicit=settings.base_explicit)
            changed = changed_lines(root, base)
        except GitError as exc:
            raise UsageError(str(exc)) from exc

    targets: list[Target] = []
    for path, rel in iter_python_files(root, settings.paths):
        if settings.is_excluded(rel):
            continue
        if changed is not None and rel not in changed:
            continue
        lines = changed.get(rel) if changed is not None else None
        if changed is not None and lines is not None and not lines:
            continue
        try:
            targets.extend(find_targets(path, rel, lines))
        except (cst.ParserSyntaxError, UnicodeDecodeError) as exc:
            warnings.append(f"cannot parse {rel}: {str(exc).splitlines()[0]}")
    return targets, warnings


def _timeout_for(tests: list[str], cmap: coverage_map.CoverageMap, fixed: float | None) -> float:
    if fixed is not None:
        return fixed
    return _STARTUP_ALLOWANCE + _TIMEOUT_FACTOR * sum(cmap.durations.get(t, 0.0) for t in tests)


def run(settings: Settings, stream: TextIO | None = None) -> Outcome:
    """Run pytest-pseudo end to end and return the exit code and summary."""
    out = stream or sys.stdout
    started = time.monotonic()
    targets, warnings = collect_targets(settings)
    if not targets:
        if not settings.quiet:
            scope = "changed functions" if settings.diff else "functions"
            out.write(f"pytest-pseudo: no {scope} to check.\n")
        empty = Summary([], time.monotonic() - started, 0, 0, warnings)
        _write_files(settings, empty)
        return Outcome(EXIT_OK, empty)

    try:
        known = baseline.load(settings.root / settings.baseline)
    except baseline.BaselineError as exc:
        raise UsageError(str(exc)) from exc

    checkable = [t for t in targets if not t.skip_reason]
    try:
        cmap = (
            coverage_map.build(settings.root, checkable, settings.pytest_args, use_cache=settings.use_cache)
            if checkable
            else coverage_map.CoverageMap()
        )
    except coverage_map.MappingError as exc:
        raise UsageError(str(exc)) from exc
    failing = cmap.failing_tests()
    if failing:
        warnings.append(
            f"{len(failing)} test(s) fail without any mutation and were left out: "
            + ", ".join(failing[:3])
            + (" ..." if len(failing) > 3 else "")
        )

    jobs: list[MutantJob] = []
    plans: dict[int, tuple[Target, list[Mutant], list[str], dict[int, str]]] = {}
    source_cache: dict[Path, str] = {}
    for index, target in enumerate(targets):
        mutants = plan(target)
        tests = cmap.tests_for(target) if not target.skip_reason else []
        keys: dict[int, str] = {}
        if mutants and tests:
            source = source_cache.setdefault(target.path, target.path.read_text(encoding="utf-8"))
            for m_index, mutant in enumerate(mutants):
                key = f"{index}:{m_index}"
                keys[m_index] = key
                try:
                    mutated = apply_mutant(source, target, mutant)
                except (MutationError, cst.ParserSyntaxError) as exc:
                    warnings.append(f"{target.relpath}:{target.lineno} {target.qualname}: {exc}")
                    continue
                jobs.append(
                    MutantJob(
                        key=key,
                        target_path=target.path,
                        source=mutated,
                        tests=tuple(tests),
                        timeout=_timeout_for(tests, cmap, settings.timeout),
                    )
                )
        plans[index] = (target, mutants, tests, keys)

    workdir = Path(tempfile.mkdtemp(prefix="pytest-pseudo-"))
    try:
        results = run_all(settings.root, jobs, settings.pytest_args, workdir, settings.jobs)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    function_results: list[FunctionResult] = [
        classify(target, mutants, tests, results, keys) for target, mutants, tests, keys in plans.values()
    ]
    baseline.mark_new(function_results, known)
    tests_used = {t for _, _, tests, _ in plans.values() for t in tests}
    summary = Summary(function_results, time.monotonic() - started, len(tests_used), len(jobs), warnings)

    if settings.baseline_write:
        count = baseline.write(settings.root / settings.baseline, function_results)
        if not settings.quiet:
            out.write(f"pytest-pseudo: wrote {count} finding(s) to {settings.baseline}\n")
        for result in function_results:
            result.new = False
        _write_files(settings, summary)
        return Outcome(EXIT_OK, summary)

    if not settings.quiet:
        terminal.write(summary, verbose=settings.verbose, colour=settings.color, stream=out)
    _write_files(settings, summary)
    return Outcome(_exit_code(settings, summary), summary)


def _write_files(settings: Settings, summary: Summary) -> None:
    if settings.json_out:
        json_report.write(summary, settings.root / settings.json_out)
    if settings.sarif_out:
        sarif.write(summary, settings.root / settings.sarif_out)


def _exit_code(settings: Settings, summary: Summary) -> int:
    if settings.fail_on == "never":
        return EXIT_OK
    findings = summary.findings if settings.fail_on == "any" else summary.new_findings
    return EXIT_FINDINGS if findings else EXIT_OK


__all__ = [
    "EXIT_FINDINGS",
    "EXIT_INTERNAL",
    "EXIT_OK",
    "EXIT_USAGE",
    "Outcome",
    "UsageError",
    "Verdict",
    "run",
]
