"""End-to-end verdicts on sample projects whose right answers are known."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from helpers import FIXTURES, copy_fixture, git, run_cli, run_json, tree_hashes, verdicts, write_files

pytestmark = pytest.mark.slow

FIXTURE_NAMES = sorted(p.name for p in FIXTURES.iterdir() if (p / "expected.json").is_file())


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_fixture_verdicts(name: str, tmp_path: Path) -> None:
    root, meta = copy_fixture(name, tmp_path)
    before = tree_hashes(root)
    proc, report = run_json(root, "-j", "2", *meta["args"])
    assert verdicts(report) == meta["expected"], proc.stdout + proc.stderr
    assert tree_hashes(root) == before, "a run must never modify project files"
    expect_findings = any(v in ("pseudo", "partial") for v in meta["expected"].values())
    assert proc.returncode == (1 if expect_findings else 0), proc.stdout + proc.stderr


def test_failing_tests_are_reported_and_left_out(tmp_path: Path) -> None:
    root, _ = copy_fixture("failing_baseline_test", tmp_path)
    proc, report = run_json(root)
    assert any("fail without any mutation" in w for w in report["warnings"])
    fn = report["functions"][0]
    assert fn["tests"] == ["tests/test_calc.py::test_add_runs"]
    assert proc.returncode == 1


def _diff_project(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    write_files(
        root,
        {
            "pyproject.toml": '[tool.pytest.ini_options]\npythonpath = ["src"]\n',
            "src/app/__init__.py": "",
            "src/app/core.py": """
                def old_weak(x: int) -> int:
                    return x + 1


                def stable(x: int) -> int:
                    return x * 2
            """,
            "tests/test_core.py": """
                from app.core import old_weak, stable


                def test_old_weak():
                    old_weak(1)


                def test_stable():
                    assert stable(2) == 4
            """,
        },
    )
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    git(root, "checkout", "-q", "-b", "feature")
    return root


def test_diff_scope_checks_only_changed_functions(tmp_path: Path) -> None:
    root = _diff_project(tmp_path)
    core = root / "src/app/core.py"
    core.write_text(core.read_text() + "\n\ndef added(x: int) -> int:\n    return x - 1\n", encoding="utf-8")
    tests = root / "tests/test_core.py"
    tests.write_text(
        tests.read_text() + "\n\ndef test_added():\n    from app.core import added\n    added(3)\n"
    )
    proc, report = run_json(root, "--diff", "main")
    assert verdicts(report) == {"added": "pseudo"}, proc.stdout + proc.stderr
    assert proc.returncode == 1


def test_diff_with_no_changes_exits_clean(tmp_path: Path) -> None:
    root = _diff_project(tmp_path)
    proc = run_cli(root, "--diff", "main")
    assert proc.returncode == 0
    assert "no changed functions" in proc.stdout


def test_diff_unknown_base_is_a_usage_error(tmp_path: Path) -> None:
    root = _diff_project(tmp_path)
    proc = run_cli(root, "--diff", "does-not-exist")
    assert proc.returncode == 2
    assert "not found" in proc.stderr


def test_untracked_file_counts_as_changed(tmp_path: Path) -> None:
    root = _diff_project(tmp_path)
    write_files(root, {"src/app/fresh.py": "def fresh() -> bool:\n    return True\n"})
    write_files(
        root,
        {
            "tests/test_fresh.py": (
                "from app.fresh import fresh\n\ndef test_fresh():\n    assert fresh() is True\n"
            )
        },
    )
    _, report = run_json(root, "--diff", "main")
    assert verdicts(report) == {"fresh": "tested"}


def test_baseline_flow(tmp_path: Path) -> None:
    root, _ = copy_fixture("untested_return", tmp_path)
    write_proc = run_cli(root, "--baseline-write", "--no-cache")
    assert write_proc.returncode == 0, write_proc.stdout + write_proc.stderr
    assert (root / ".pseudo-baseline.json").is_file()

    proc, report = run_json(root)
    assert proc.returncode == 0
    assert report["summary"]["new_findings"] == 0
    assert report["summary"]["findings"] == 1

    write_files(root, {"src/app/extra.py": "def flag() -> bool:\n    return True\n"})
    write_files(root, {"tests/test_extra.py": "from app.extra import flag\n\ndef test_flag():\n    flag()\n"})
    proc, report = run_json(root)
    assert proc.returncode == 1
    new = [f["function"] for f in report["functions"] if f["new"]]
    assert new == ["flag"]

    proc_any = run_cli(root, "--fail-on", "never", "--no-cache")
    assert proc_any.returncode == 0


def test_pytest_plugin_entry_point(tmp_path: Path) -> None:
    root, _ = copy_fixture("bool_half", tmp_path)
    proc = subprocess.run(
        [*_python(), "-m", "pytest", "--pseudo", "--pseudo-json", "out.json", "tests"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        env=_env(),
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "PARTIAL" in proc.stdout
    assert (root / "out.json").is_file()


def test_suite_that_cannot_run_is_a_usage_error(tmp_path: Path) -> None:
    root, _ = copy_fixture("untested_return", tmp_path)
    (root / "tests/test_money.py").write_text("import does_not_exist\n", encoding="utf-8")
    proc = run_cli(root, "--no-cache")
    assert proc.returncode == 2
    assert "could not run" in proc.stderr


def test_cache_is_reused(tmp_path: Path) -> None:
    root, _ = copy_fixture("well_tested", tmp_path)
    first = run_cli(root)
    assert first.returncode == 0, first.stdout + first.stderr
    assert list((root / ".pytest-pseudo-cache").glob("map-*.json"))
    second = run_cli(root)
    assert second.returncode == 0
    assert second.stdout.splitlines()[-1] == first.stdout.splitlines()[-1]


def _python() -> list[str]:
    import sys

    return [sys.executable]


def _env() -> dict[str, str]:
    import os

    from helpers import SRC

    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(SRC), env.get("PYTHONPATH", "")) if p)
    env["NO_COLOR"] = "1"
    return env


def test_every_test_that_runs_a_function_is_mapped(tmp_path: Path) -> None:
    """Regression: each covering test must be found, not only the first one to run a line."""
    root = tmp_path / "proj"
    write_files(
        root,
        {
            "pyproject.toml": '[tool.pytest.ini_options]\npythonpath = ["src"]\n',
            "src/app/__init__.py": "",
            "src/app/core.py": "def double(x: int) -> int:\n    return x * 2\n",
            "tests/test_a.py": "from app.core import double\n\ndef test_weak():\n    double(1)\n",
            "tests/test_b.py": (
                "from app.core import double\n\ndef test_strong():\n    assert double(2) == 4\n"
            ),
        },
    )
    proc, report = run_json(root)
    fn = report["functions"][0]
    assert fn["tests"] == ["tests/test_a.py::test_weak", "tests/test_b.py::test_strong"], proc.stdout
    assert fn["verdict"] == "tested"
