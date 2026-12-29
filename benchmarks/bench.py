"""Benchmark: 50 changed functions, 400 tests. Fails if it takes longer than the budget.

Usage: python benchmarks/bench.py [--budget SECONDS] [--jobs N]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FUNCTIONS = 50
TESTS_PER_FUNCTION = 8


def build(root: Path) -> None:
    (root / "src" / "bench").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "src" / "bench" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pyproject.toml").write_text('[tool.pytest.ini_options]\npythonpath = ["src"]\n', encoding="utf-8")
    lines = []
    for i in range(FUNCTIONS):
        lines.append(f"def f{i}(x: int) -> int:\n    return x * {i + 2} + {i}\n\n")
    (root / "src" / "bench" / "funcs.py").write_text("\n".join(lines), encoding="utf-8")
    tests = ["from bench import funcs\n"]
    for i in range(FUNCTIONS):
        for j in range(TESTS_PER_FUNCTION):
            check = f"== {j * (i + 2) + i}" if j % 2 == 0 else "is not None"
            tests.append(f"\ndef test_f{i}_{j}():\n    assert funcs.f{i}({j}) {check}\n")
    (root / "tests" / "test_funcs.py").write_text("".join(tests), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget", type=float, default=60.0)
    parser.add_argument("--jobs", default="auto")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root)
        started = time.monotonic()
        proc = subprocess.run(
            [sys.executable, "-m", "pytest_pseudo.cli", "--no-cache", "-j", args.jobs, "-q"],
            cwd=root,
            check=False,
        )
        elapsed = time.monotonic() - started
    print(f"benchmark: {FUNCTIONS} functions, {FUNCTIONS * TESTS_PER_FUNCTION} tests, {elapsed:.1f}s")
    if proc.returncode != 0:
        print(f"benchmark: unexpected exit code {proc.returncode}")
        return 1
    if elapsed > args.budget:
        print(f"benchmark: over budget ({args.budget:.0f}s)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
