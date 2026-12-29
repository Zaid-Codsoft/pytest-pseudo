"""pytest plugin loaded with ``-p`` in the coverage-map run. Not for direct use.

Coverage starts when this module is imported, which pytest does while parsing
``-p`` options, before any conftest or test module is imported. Each test runs
under its own coverage context named after its node id.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import coverage
import pytest

_OUT = os.environ.get("PYTEST_PSEUDO_MAP_OUT")
_cov: coverage.Coverage | None = None
_outcomes: dict[str, dict[str, Any]] = {}

if _OUT:
    _include = json.loads(os.environ.get("PYTEST_PSEUDO_INCLUDE", "[]"))
    _cov = coverage.Coverage(
        data_file=str(Path(_OUT) / "coverage.db"),
        include=_include or None,
        branch=False,
        config_file=False,
    )
    _cov.start()


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    if _cov is not None:
        _cov.switch_context(item.nodeid)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if _cov is None:
        return
    entry = _outcomes.setdefault(report.nodeid, {"outcome": "passed", "duration": 0.0})
    entry["duration"] += report.duration
    if report.failed:
        entry["outcome"] = "failed"
    elif report.skipped and report.when in ("setup", "call") and entry["outcome"] == "passed":
        entry["outcome"] = "skipped"


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if _cov is None or not _OUT:
        return
    _cov.switch_context("")
    _cov.stop()
    _cov.save()
    Path(_OUT, "outcomes.json").write_text(json.dumps(_outcomes), encoding="utf-8")
