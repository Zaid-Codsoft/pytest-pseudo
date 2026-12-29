"""Settings: defaults, ``[tool.pytest-pseudo]`` in pyproject.toml, and CLI overrides."""

from __future__ import annotations

import fnmatch
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised on Python 3.10 only
    import tomli as tomllib

FAIL_ON_CHOICES = ("new", "any", "never")
DEFAULT_BASE = "origin/main"
DEFAULT_BASELINE = ".pseudo-baseline.json"

DEFAULT_EXCLUDE: tuple[str, ...] = (
    "**/tests/**",
    "**/test/**",
    "**/testing/**",
    "**/test_*.py",
    "**/*_test.py",
    "**/conftest.py",
    "**/.*/**",
    "**/venv/**",
    "**/env/**",
    "**/build/**",
    "**/dist/**",
    "**/site-packages/**",
    "**/node_modules/**",
    "**/__pycache__/**",
    "**/docs/**",
    "**/setup.py",
    "**/noxfile.py",
)

_KNOWN_KEYS = {
    "base",
    "paths",
    "exclude",
    "extend-exclude",
    "timeout",
    "workers",
    "fail-on",
    "baseline",
    "pytest-args",
}


class ConfigError(Exception):
    """Raised for invalid configuration or command-line values."""


@dataclass
class Settings:
    """Everything one run needs, after merging defaults, file config and CLI."""

    root: Path
    paths: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE))
    diff: bool = False
    base: str = DEFAULT_BASE
    base_explicit: bool = False
    jobs: int = 1
    timeout: float | None = None
    fail_on: str = "new"
    baseline: Path = Path(DEFAULT_BASELINE)
    baseline_write: bool = False
    json_out: Path | None = None
    sarif_out: Path | None = None
    pytest_args: list[str] = field(default_factory=list)
    use_cache: bool = True
    verbose: bool = False
    quiet: bool = False
    color: bool | None = None

    def is_excluded(self, relpath: str) -> bool:
        """Return True if a POSIX relative path matches any exclude pattern."""
        rooted = "/" + relpath
        return any(
            fnmatch.fnmatchcase(relpath, pat) or fnmatch.fnmatchcase(rooted, pat) for pat in self.exclude
        )


def auto_jobs() -> int:
    """Default worker count: the number of CPUs, at least 1."""
    return max(1, os.cpu_count() or 1)


def parse_jobs(value: Any) -> int:
    """Turn ``"auto"`` or a positive integer into a worker count."""
    if value in ("auto", None):
        return auto_jobs()
    try:
        jobs = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"workers must be 'auto' or a positive integer, got {value!r}") from exc
    if jobs < 1:
        raise ConfigError(f"workers must be at least 1, got {jobs}")
    return jobs


def _str_list(key: str, value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    raise ConfigError(f"'{key}' must be a string or a list of strings")


def load_file_config(root: Path) -> dict[str, Any]:
    """Read ``[tool.pytest-pseudo]`` from ``root/pyproject.toml``; empty if absent."""
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return {}
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"cannot parse {pyproject}: {exc}") from exc
    section = data.get("tool", {}).get("pytest-pseudo", {})
    if not isinstance(section, dict):
        raise ConfigError("[tool.pytest-pseudo] must be a table")
    unknown = sorted(set(section) - _KNOWN_KEYS)
    if unknown:
        raise ConfigError(
            f"unknown key(s) in [tool.pytest-pseudo]: {', '.join(unknown)}; "
            f"allowed: {', '.join(sorted(_KNOWN_KEYS))}"
        )
    return section


def apply_file_config(settings: Settings, section: dict[str, Any]) -> None:
    """Merge a ``[tool.pytest-pseudo]`` table into settings (CLI is applied later)."""
    if "base" in section:
        if not isinstance(section["base"], str) or not section["base"]:
            raise ConfigError("'base' must be a non-empty string")
        settings.base = section["base"]
        settings.base_explicit = True
    if "paths" in section:
        settings.paths = _str_list("paths", section["paths"])
    if "exclude" in section:
        settings.exclude = _str_list("exclude", section["exclude"])
    if "extend-exclude" in section:
        settings.exclude.extend(_str_list("extend-exclude", section["extend-exclude"]))
    if "timeout" in section:
        settings.timeout = parse_timeout(section["timeout"])
    if "workers" in section:
        settings.jobs = parse_jobs(section["workers"])
    if "fail-on" in section:
        settings.fail_on = parse_fail_on(section["fail-on"])
    if "baseline" in section:
        if not isinstance(section["baseline"], str) or not section["baseline"]:
            raise ConfigError("'baseline' must be a non-empty string")
        settings.baseline = Path(section["baseline"])
    if "pytest-args" in section:
        settings.pytest_args = _str_list("pytest-args", section["pytest-args"])


def parse_timeout(value: Any) -> float:
    """Validate a per-mutant timeout in seconds."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ConfigError(f"timeout must be a number of seconds, got {value!r}")
    try:
        seconds = float(value)
    except ValueError as exc:
        raise ConfigError(f"timeout must be a number of seconds, got {value!r}") from exc
    if seconds <= 0:
        raise ConfigError(f"timeout must be greater than 0, got {seconds}")
    return seconds


def parse_fail_on(value: Any) -> str:
    """Validate the fail-on policy."""
    if value not in FAIL_ON_CHOICES:
        raise ConfigError(f"fail-on must be one of {', '.join(FAIL_ON_CHOICES)}, got {value!r}")
    return str(value)


def default_paths(root: Path) -> list[str]:
    """``src`` when the project uses a src layout, otherwise the project root."""
    return ["src"] if (root / "src").is_dir() else ["."]
