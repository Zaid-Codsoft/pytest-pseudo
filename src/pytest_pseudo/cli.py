"""Command-line entry point: ``pytest-pseudo``."""

from __future__ import annotations

import argparse
import shlex
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .config import (
    DEFAULT_BASE,
    ConfigError,
    Settings,
    apply_file_config,
    auto_jobs,
    default_paths,
    load_file_config,
    parse_fail_on,
    parse_jobs,
    parse_timeout,
)
from .engine import EXIT_INTERNAL, EXIT_USAGE, UsageError, run

_DIFF_DEFAULT = "__configured__"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pytest-pseudo",
        description=(
            "Find functions your tests run but would never notice breaking. Each function's "
            "body is replaced with a trivial one and its covering tests are re-run."
        ),
    )
    parser.add_argument("paths", nargs="*", help="source files or folders to check (default: config or src/)")
    parser.add_argument(
        "--diff",
        nargs="?",
        const=_DIFF_DEFAULT,
        default=None,
        metavar="BASE",
        help=f"only check functions changed since BASE (default: config base or {DEFAULT_BASE})",
    )
    parser.add_argument("-j", "--jobs", help="parallel workers, or 'auto' (default: CPU count)")
    parser.add_argument("--timeout", help="seconds allowed per mutant run (default: from test durations)")
    parser.add_argument("--fail-on", choices=["new", "any", "never"], help="when to exit 1 (default: new)")
    parser.add_argument("--baseline", metavar="FILE", help="baseline file (default: .pseudo-baseline.json)")
    parser.add_argument(
        "--baseline-write", action="store_true", help="record current findings as the baseline"
    )
    parser.add_argument("--json", dest="json_out", metavar="FILE", help="write a JSON report")
    parser.add_argument("--sarif", dest="sarif_out", metavar="FILE", help="write a SARIF 2.1.0 report")
    parser.add_argument(
        "--pytest-args",
        metavar="ARGS",
        help='arguments for pytest, as one string, e.g. "tests/unit -k fast"',
    )
    parser.add_argument("--no-cache", action="store_true", help="always re-run the coverage map")
    parser.add_argument("-v", "--verbose", action="store_true", help="list every function, not only findings")
    parser.add_argument("-q", "--quiet", action="store_true", help="print nothing; use the exit code")
    colour = parser.add_mutually_exclusive_group()
    colour.add_argument("--color", dest="color", action="store_true", default=None, help="force colour")
    colour.add_argument("--no-color", dest="color", action="store_false", help="disable colour")
    parser.add_argument("--version", action="version", version=f"pytest-pseudo {__version__}")
    return parser


def settings_from_args(ns: argparse.Namespace, root: Path) -> Settings:
    """Merge defaults, ``[tool.pytest-pseudo]`` and CLI options (CLI wins)."""
    settings = Settings(root=root, jobs=auto_jobs())
    apply_file_config(settings, load_file_config(root))
    if ns.paths:
        settings.paths = list(ns.paths)
    if not settings.paths:
        settings.paths = default_paths(root)
    if ns.diff is not None:
        settings.diff = True
        if ns.diff != _DIFF_DEFAULT:
            settings.base = ns.diff
            settings.base_explicit = True
    if ns.jobs is not None:
        settings.jobs = parse_jobs(ns.jobs)
    if ns.timeout is not None:
        settings.timeout = parse_timeout(ns.timeout)
    if ns.fail_on is not None:
        settings.fail_on = parse_fail_on(ns.fail_on)
    if ns.baseline:
        settings.baseline = Path(ns.baseline)
    settings.baseline_write = ns.baseline_write
    settings.json_out = Path(ns.json_out) if ns.json_out else None
    settings.sarif_out = Path(ns.sarif_out) if ns.sarif_out else None
    if ns.pytest_args is not None:
        settings.pytest_args = shlex.split(ns.pytest_args)
    settings.use_cache = not ns.no_cache
    settings.verbose = ns.verbose
    settings.quiet = ns.quiet
    settings.color = ns.color
    return settings


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    ns = parser.parse_args(argv)
    try:
        settings = settings_from_args(ns, Path.cwd())
        return run(settings).exit_code
    except (ConfigError, UsageError) as exc:
        print(f"pytest-pseudo: error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("pytest-pseudo: interrupted", file=sys.stderr)
        return EXIT_INTERNAL
    except Exception:
        traceback.print_exc()
        print(
            "pytest-pseudo: internal error. Please report it at "
            "https://github.com/Zaid-Codsoft/pytest-pseudo/issues",
            file=sys.stderr,
        )
        return EXIT_INTERNAL


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
