"""Run pytest in subprocesses: once to map coverage, then once per mutant."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

# Exit codes from pytest.ExitCode, spelled out so this module needs no pytest import.
_PYTEST_OK = 0
_PYTEST_USAGE_ERROR = 4
_PYTEST_NO_TESTS = 5


class MutantStatus(str, Enum):
    """Outcome of running the covering tests against one mutant."""

    KILLED = "killed"
    SURVIVED = "survived"
    TIMEOUT = "timeout"
    ERROR = "error"
    NOT_APPLIED = "not_applied"


@dataclass(frozen=True)
class MutantJob:
    """Everything one subprocess run needs."""

    key: str
    target_path: Path
    source: str
    tests: tuple[str, ...]
    timeout: float


@dataclass(frozen=True)
class MutantResult:
    key: str
    status: MutantStatus
    duration: float
    detail: str = ""


def isolation_args() -> list[str]:
    """Flags that keep the user's pytest plugins from fighting our runs.

    Coverage plugins would replace our tracer and xdist would scatter tests
    across workers, so both are turned off when installed.
    """
    args = ["-p", "no:cacheprovider", "-p", "no:randomly"]
    if importlib.util.find_spec("pytest_cov") is not None:
        args.append("--no-cov")
    if importlib.util.find_spec("xdist") is not None:
        args += ["-n", "0"]
    return args


_VALUE_OPTIONS = frozenset(
    {
        "-o",
        "--override-ini",
        "-c",
        "--config-file",
        "-p",
        "--rootdir",
        "--confcutdir",
        "--import-mode",
        "-W",
        "--pythonwarnings",
        "--basetemp",
        "--capture",
    }
)
_SELECTION_OPTIONS = frozenset({"-k", "-m"})


def mutant_passthrough(args: Sequence[str]) -> list[str]:
    """User pytest args that still apply when tests are chosen by node id.

    Positional paths and -k/-m selection are dropped: the node ids already pick
    the tests. Options that change how tests run (-o, -p, --import-mode, ...) stay.
    """
    kept: list[str] = []
    it = iter(args)
    for arg in it:
        if arg in _SELECTION_OPTIONS:
            next(it, None)
            continue
        if any(arg.startswith(opt) and len(arg) > len(opt) for opt in _SELECTION_OPTIONS):
            continue
        if arg in _VALUE_OPTIONS:
            value = next(it, None)
            kept.append(arg)
            if value is not None:
                kept.append(value)
            continue
        if arg.startswith("-"):
            kept.append(arg)
    return kept


def _child_env(extra: dict[str, str]) -> dict[str, str]:
    env = dict(os.environ)
    env.update(extra)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # A coverage.py started from the environment would fight the mapper's own tracer.
    env.pop("COVERAGE_PROCESS_START", None)
    env.setdefault("PYTHONHASHSEED", "0")
    # The child must import this package even when it runs from a source checkout.
    package_root = str(Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (package_root, env.get("PYTHONPATH", "")) if p)
    return env


def _tail(text: str, lines: int = 25) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


@dataclass(frozen=True)
class MapRun:
    out_dir: Path
    exit_code: int
    output: str


def run_mapping(root: Path, include: Sequence[str], pytest_args: Sequence[str], out_dir: Path) -> MapRun:
    """Run the whole selected suite once, recording per-test coverage contexts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "pytest_pseudo._mapper_plugin",
        *isolation_args(),
        "-q",
        "--no-header",
        *pytest_args,
    ]
    env = _child_env(
        {
            "PYTEST_PSEUDO_MAP_OUT": str(out_dir),
            "PYTEST_PSEUDO_INCLUDE": json.dumps(list(include)),
            # coverage's sys.monitoring core (the default on Python 3.14) records each
            # line only the first time it runs, so later tests would get no context.
            # The trace-function core records every test that runs a line.
            "COVERAGE_CORE": "ctrace",
        }
    )
    proc = subprocess.run(
        cmd,
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return MapRun(out_dir, proc.returncode, _tail(proc.stdout + "\n" + proc.stderr))


def run_mutant(root: Path, job: MutantJob, pytest_args: Sequence[str], workdir: Path) -> MutantResult:
    """Run the covering tests with the mutant served in place of the real module."""
    job_dir = Path(tempfile.mkdtemp(prefix="mutant-", dir=workdir))
    spec_file = job_dir / "mutant.json"
    marker = job_dir / "applied"
    args_file = job_dir / "tests.txt"
    spec_file.write_text(
        json.dumps(
            {"target_path": str(job.target_path), "source": job.source, "applied_marker": str(marker)}
        ),
        encoding="utf-8",
    )
    args_file.write_text("\n".join(job.tests) + "\n", encoding="utf-8")
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "pytest_pseudo._mutant_plugin",
        *isolation_args(),
        "-x",
        "-q",
        "--no-header",
        *mutant_passthrough(pytest_args),
        f"@{args_file}",
    ]
    env = _child_env({"PYTEST_PSEUDO_MUTANT": str(spec_file)})
    started = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=job.timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return MutantResult(job.key, MutantStatus.TIMEOUT, time.monotonic() - started)
    duration = time.monotonic() - started
    applied = marker.exists()
    output = _tail(proc.stdout + "\n" + proc.stderr, 15)
    if not applied:
        return MutantResult(job.key, MutantStatus.NOT_APPLIED, duration, output)
    if proc.returncode == _PYTEST_OK:
        return MutantResult(job.key, MutantStatus.SURVIVED, duration)
    if proc.returncode == _PYTEST_NO_TESTS:
        return MutantResult(job.key, MutantStatus.ERROR, duration, "no tests collected\n" + output)
    if proc.returncode == _PYTEST_USAGE_ERROR:
        return MutantResult(job.key, MutantStatus.ERROR, duration, output)
    # These tests passed against the original code, so any other failure,
    # including a crash or os._exit, was caused by the mutant.
    return MutantResult(job.key, MutantStatus.KILLED, duration)


def run_all(
    root: Path,
    jobs: Iterable[MutantJob],
    pytest_args: Sequence[str],
    workdir: Path,
    workers: int,
) -> dict[str, MutantResult]:
    """Run mutant jobs in parallel; each job is its own subprocess."""
    job_list = list(jobs)
    if not job_list:
        return {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = pool.map(lambda job: run_mutant(root, job, pytest_args, workdir), job_list)
        return {result.key: result for result in results}
