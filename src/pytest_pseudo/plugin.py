"""pytest plugin: ``pytest --pseudo`` runs pytest-pseudo instead of the normal session."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

_FLAG_OPTIONS = {"--pseudo", "--pseudo-diff", "--pseudo-baseline-write", "--pseudo-no-cache"}
_VALUE_OPTIONS = {
    "--pseudo-base",
    "--pseudo-jobs",
    "--pseudo-json",
    "--pseudo-sarif",
    "--pseudo-baseline",
    "--pseudo-fail-on",
    "--pseudo-timeout",
}


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("pseudo", "pytest-pseudo: find covered but untested functions")
    group.addoption("--pseudo", action="store_true", help="run pytest-pseudo instead of the tests")
    group.addoption("--pseudo-diff", action="store_true", help="only check functions changed since the base")
    group.addoption("--pseudo-base", default=None, metavar="REF", help="base ref for --pseudo-diff")
    group.addoption("--pseudo-jobs", default=None, metavar="N", help="parallel workers or 'auto'")
    group.addoption("--pseudo-json", default=None, metavar="FILE", help="write a JSON report")
    group.addoption("--pseudo-sarif", default=None, metavar="FILE", help="write a SARIF report")
    group.addoption("--pseudo-baseline", default=None, metavar="FILE", help="baseline file")
    group.addoption("--pseudo-baseline-write", action="store_true", help="record findings as the baseline")
    group.addoption("--pseudo-fail-on", default=None, choices=["new", "any", "never"], help="when to fail")
    group.addoption("--pseudo-timeout", default=None, metavar="SECONDS", help="seconds per mutant run")
    group.addoption("--pseudo-no-cache", action="store_true", help="always re-run the coverage map")


def strip_pseudo_args(args: Sequence[str]) -> list[str]:
    """Remove our own options so the remaining args can be handed to inner pytest runs."""
    kept: list[str] = []
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        name = arg.split("=", 1)[0]
        if name in _FLAG_OPTIONS:
            continue
        if name in _VALUE_OPTIONS:
            skip_next = "=" not in arg
            continue
        kept.append(arg)
    return kept


def _cli_args(config: pytest.Config) -> list[str]:
    args: list[str] = []
    base = config.getoption("pseudo_base")
    if base is not None:
        args.append(f"--diff={base}")
    elif config.getoption("pseudo_diff"):
        args.append("--diff")
    for option, flag in (
        ("pseudo_jobs", "--jobs"),
        ("pseudo_json", "--json"),
        ("pseudo_sarif", "--sarif"),
        ("pseudo_baseline", "--baseline"),
        ("pseudo_fail_on", "--fail-on"),
        ("pseudo_timeout", "--timeout"),
    ):
        value = config.getoption(option)
        if value is not None:
            args.append(f"{flag}={value}")
    if config.getoption("pseudo_baseline_write"):
        args.append("--baseline-write")
    if config.getoption("pseudo_no_cache"):
        args.append("--no-cache")
    return args


@pytest.hookimpl(tryfirst=True)
def pytest_cmdline_main(config: pytest.Config) -> int | None:
    if not config.getoption("pseudo"):
        return None
    import shlex

    from .cli import main

    inner = strip_pseudo_args(list(config.invocation_params.args))
    argv = _cli_args(config)
    if inner:
        argv.append(f"--pytest-args={shlex.join(inner)}")
    return main(argv)
