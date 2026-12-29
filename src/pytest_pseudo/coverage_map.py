"""Which tests run which function, from per-test coverage contexts, with a cache."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from coverage import CoverageData

from . import __version__
from .runner import run_mapping
from .targets import Target

CACHE_DIR = ".pytest-pseudo-cache"


class MappingError(Exception):
    """Raised when the baseline test run cannot be used."""


@dataclass
class CoverageMap:
    """Per-file line -> test node ids, plus each test's baseline outcome and duration."""

    lines: dict[str, dict[int, set[str]]] = field(default_factory=dict)
    outcomes: dict[str, str] = field(default_factory=dict)
    durations: dict[str, float] = field(default_factory=dict)
    exit_code: int = 0
    output: str = ""
    from_cache: bool = False

    def tests_for(self, target: Target) -> list[str]:
        """Passing tests that execute any line of the target's body, in a stable order."""
        by_line = self.lines.get(_key(target.path), {})
        tests: set[str] = set()
        for line in range(target.body_start, target.end_line + 1):
            tests.update(by_line.get(line, ()))
        return sorted(t for t in tests if t and self.outcomes.get(t) == "passed")

    def failing_tests(self) -> list[str]:
        return sorted(t for t, outcome in self.outcomes.items() if outcome == "failed")

    def to_json(self) -> str:
        return json.dumps(
            {
                "lines": {
                    f: {str(n): sorted(ts) for n, ts in by_line.items()} for f, by_line in self.lines.items()
                },
                "outcomes": self.outcomes,
                "durations": self.durations,
                "exit_code": self.exit_code,
                "output": self.output,
            }
        )

    @classmethod
    def from_json(cls, text: str) -> CoverageMap:
        data = json.loads(text)
        return cls(
            lines={f: {int(n): set(ts) for n, ts in by_line.items()} for f, by_line in data["lines"].items()},
            outcomes=data["outcomes"],
            durations=data["durations"],
            exit_code=data["exit_code"],
            output=data["output"],
            from_cache=True,
        )


def _key(path: Path) -> str:
    return str(path.resolve())


def _read(out_dir: Path, include: Sequence[str]) -> CoverageMap:
    outcomes_file = out_dir / "outcomes.json"
    if not outcomes_file.is_file():
        raise MappingError("the coverage-map run did not finish (no outcomes recorded)")
    raw = json.loads(outcomes_file.read_text(encoding="utf-8"))
    result = CoverageMap(
        outcomes={k: v["outcome"] for k, v in raw.items()},
        durations={k: float(v["duration"]) for k, v in raw.items()},
    )
    data = CoverageData(basename=str(out_dir / "coverage.db"))
    data.read()
    measured = {_key(Path(f)): f for f in data.measured_files()}
    for wanted in include:
        actual = measured.get(_key(Path(wanted)))
        if actual is None:
            continue
        contexts = data.contexts_by_lineno(actual)
        result.lines[_key(Path(wanted))] = {int(n): set(ctx) for n, ctx in contexts.items()}
    return result


def project_fingerprint(root: Path, files: Iterable[Path], pytest_args: Sequence[str]) -> str:
    """Hash of every Python file that can affect test results, plus the pytest args."""
    digest = hashlib.sha256()
    digest.update(__version__.encode())
    digest.update("\0".join(pytest_args).encode())
    for file in sorted(set(files)):
        try:
            digest.update(str(file.relative_to(root)).encode())
            digest.update(file.read_bytes())
        except (OSError, ValueError):
            continue
    return digest.hexdigest()[:24]


def project_python_files(root: Path) -> list[Path]:
    """All .py files and test config files that could change the outcome of a test run."""
    skip = {".git", ".venv", "venv", "env", ".tox", ".nox", "node_modules", "build", "dist", CACHE_DIR}
    found: list[Path] = []
    for path in root.rglob("*"):
        parts = set(path.relative_to(root).parts)
        if parts & skip or any(p.endswith(".egg-info") or p == "__pycache__" for p in parts):
            continue
        if path.is_file() and (
            path.suffix == ".py" or path.name in {"pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini"}
        ):
            found.append(path)
    return found


def build(
    root: Path,
    targets: Sequence[Target],
    pytest_args: Sequence[str],
    *,
    use_cache: bool,
) -> CoverageMap:
    """Run (or reuse) the coverage-map pass for the files holding ``targets``."""
    include = sorted({_key(t.path) for t in targets})
    cache_root = root / CACHE_DIR
    fingerprint = project_fingerprint(root, project_python_files(root), [*pytest_args, *include])
    cache_file = cache_root / f"map-{fingerprint}.json"
    if use_cache and cache_file.is_file():
        try:
            return CoverageMap.from_json(cache_file.read_text(encoding="utf-8"))
        except (ValueError, KeyError):
            cache_file.unlink(missing_ok=True)

    out_dir = cache_root / f"run-{fingerprint}"
    shutil.rmtree(out_dir, ignore_errors=True)
    cache_root.mkdir(parents=True, exist_ok=True)
    (cache_root / ".gitignore").write_text("*\n", encoding="utf-8")
    run = run_mapping(root, include, pytest_args, out_dir)
    if run.exit_code not in (0, 1):
        raise MappingError(f"the test suite could not run (pytest exit code {run.exit_code}):\n{run.output}")
    result = _read(out_dir, include)
    result.exit_code = run.exit_code
    result.output = run.output
    shutil.rmtree(out_dir, ignore_errors=True)
    if use_cache:
        for old in cache_root.glob("map-*.json"):
            old.unlink(missing_ok=True)
        cache_file.write_text(result.to_json(), encoding="utf-8")
    return result
