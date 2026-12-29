"""Edge cases of the pipeline, run in-process against small projects."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from helpers import copy_fixture, write_files
from pytest_pseudo.config import Settings
from pytest_pseudo.engine import EXIT_FINDINGS, EXIT_OK, UsageError, run

pytestmark = pytest.mark.slow


def _settings(root: Path, **kwargs) -> Settings:
    defaults = {"paths": ["src"], "jobs": 2, "use_cache": False, "quiet": False}
    defaults.update(kwargs)
    return Settings(root=root, **defaults)


def test_diff_outside_git_is_a_usage_error(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="git repository"):
        run(_settings(tmp_path, diff=True), stream=io.StringIO())


def test_unparsable_file_becomes_a_warning(tmp_path: Path) -> None:
    root, _ = copy_fixture("untested_return", tmp_path)
    write_files(root, {"src/app/broken.py": "def oops(:\n    pass\n"})
    out = io.StringIO()
    outcome = run(_settings(root, sarif_out=Path("r.sarif")), stream=out)
    assert outcome.exit_code == EXIT_FINDINGS
    assert outcome.summary is not None
    assert any("cannot parse src/app/broken.py" in w for w in outcome.summary.warnings)
    sarif = json.loads((root / "r.sarif").read_text(encoding="utf-8"))
    assert sarif["runs"][0]["results"][0]["ruleId"] == "PSEUDO001"


def test_bad_baseline_is_a_usage_error(tmp_path: Path) -> None:
    root, _ = copy_fixture("untested_return", tmp_path)
    (root / ".pseudo-baseline.json").write_text("{", encoding="utf-8")
    with pytest.raises(UsageError, match="cannot read baseline"):
        run(_settings(root), stream=io.StringIO())


def test_only_skipped_functions_needs_no_test_run(tmp_path: Path) -> None:
    write_files(tmp_path, {"src/m.py": "def f():  # pseudo: skip\n    return 1\n"})
    outcome = run(_settings(tmp_path, verbose=True), stream=io.StringIO())
    assert outcome.exit_code == EXIT_OK
    assert outcome.summary is not None
    assert [r.verdict.value for r in outcome.summary.results] == ["skipped"]


def test_quiet_and_fail_on_any(tmp_path: Path) -> None:
    root, _ = copy_fixture("untested_return", tmp_path)
    out = io.StringIO()
    run(_settings(root, baseline_write=True, quiet=True), stream=out)
    assert out.getvalue() == ""
    outcome = run(_settings(root, fail_on="any", quiet=True), stream=out)
    assert outcome.exit_code == EXIT_FINDINGS
    assert out.getvalue() == ""


def test_fixed_timeout_is_used(tmp_path: Path) -> None:
    root, _ = copy_fixture("well_tested", tmp_path)
    outcome = run(_settings(root, timeout=30.0, quiet=True), stream=io.StringIO())
    assert outcome.exit_code == EXIT_OK
