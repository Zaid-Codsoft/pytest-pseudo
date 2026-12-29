"""Shared helpers for tests that run pytest-pseudo end to end."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "golden" / "fixtures"
SRC = Path(__file__).resolve().parent.parent / "src"


def write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")


def copy_fixture(name: str, dest: Path) -> tuple[Path, dict[str, Any]]:
    root = dest / name
    shutil.copytree(FIXTURES / name, root, ignore=shutil.ignore_patterns("expected.json", "__pycache__"))
    meta = json.loads((FIXTURES / name / "expected.json").read_text(encoding="utf-8"))
    return root, meta


def run_cli(root: Path, *args: str, timeout: float = 300) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(SRC), env.get("PYTHONPATH", "")) if p)
    env["NO_COLOR"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "pytest_pseudo.cli", *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def run_json(root: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    proc = run_cli(root, "--json", "report.json", "--no-cache", *args)
    report_path = root / "report.json"
    assert report_path.is_file(), proc.stdout + proc.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report_path.unlink()
    return proc, report


def verdicts(report: dict[str, Any]) -> dict[str, str]:
    return {f["function"]: f["verdict"] for f in report["functions"]}


def tree_hashes(root: Path) -> dict[str, str]:
    """Hash every source file, to prove a run left the project untouched."""
    out = {}
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts or ".pytest-pseudo-cache" in path.parts:
            continue
        out[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
