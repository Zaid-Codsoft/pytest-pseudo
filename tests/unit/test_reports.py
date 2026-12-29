from __future__ import annotations

import json
import os
from pathlib import Path

from pytest_pseudo.classify import Verdict, classify
from pytest_pseudo.planner import plan
from pytest_pseudo.report import Summary, json_report, sarif, terminal
from pytest_pseudo.runner import MutantResult, MutantStatus
from pytest_pseudo.targets import find_targets

SOURCE = (
    "def flag(x: int) -> bool:\n    return x > 0\n\n"
    "def num(x: int) -> int:\n    return x\n\n"
    "def ok(x: int) -> int:\n    return x * 3\n\n"
    "def lonely(x: int) -> int:\n    return x * 4\n"
)


def _summary() -> Summary:
    targets = {t.qualname: t for t in find_targets(Path("pkg/m.py"), "pkg/m.py", None, source=SOURCE)}
    out = []
    for name, statuses, tests in (
        ("flag", [MutantStatus.KILLED, MutantStatus.SURVIVED], ["t::flag"]),
        ("num", [MutantStatus.SURVIVED, MutantStatus.SURVIVED], ["t::num"]),
        ("ok", [MutantStatus.KILLED, MutantStatus.KILLED], ["t::ok"]),
        ("lonely", [], []),
    ):
        target = targets[name]
        mutants = plan(target)
        keys = {i: f"{name}{i}" for i in range(len(mutants))}
        results = {f"{name}{i}": MutantResult(f"{name}{i}", s, 0.0) for i, s in enumerate(statuses)}
        out.append(classify(target, mutants, tests, results, keys))
    out[0].new = False
    return Summary(out, 1.25, 3, 6, ["a warning"])


def test_summary_counts() -> None:
    summary = _summary()
    assert summary.count(Verdict.PSEUDO) == 1
    assert summary.count(Verdict.TESTED) == 1
    assert summary.count(Verdict.ERROR) == 0
    assert summary.count(Verdict.PARTIAL) == 1
    assert [r.target.qualname for r in summary.findings] == ["flag", "num"]
    assert [r.target.qualname for r in summary.new_findings] == ["num"]


def test_terminal_render() -> None:
    text = terminal.render(_summary())
    assert "PSEUDO" in text
    assert "PARTIAL" in text
    assert "UNCOVERED" in text
    assert "(in baseline)" in text
    assert "1 function(s) tested" in text
    assert "warning: a warning" in text
    assert text.splitlines()[-2] == "1 new finding(s), 1 in baseline."
    assert "\033[" not in text
    verbose = terminal.render(_summary(), verbose=True, colour=True)
    assert "\033[32mOK" in verbose
    assert verbose.index("PSEUDO") < verbose.index("PARTIAL")


def test_use_colour(monkeypatch) -> None:
    class Tty:
        def isatty(self) -> bool:
            return True

    monkeypatch.delenv("NO_COLOR", raising=False)
    assert terminal.use_colour(Tty(), None) is True  # type: ignore[arg-type]
    assert terminal.use_colour(Tty(), False) is False  # type: ignore[arg-type]
    monkeypatch.setenv("NO_COLOR", "1")
    assert terminal.use_colour(Tty(), None) is False  # type: ignore[arg-type]
    assert os.environ["NO_COLOR"] == "1"


def test_json_report(tmp_path: Path) -> None:
    path = tmp_path / "out" / "r.json"
    json_report.write(_summary(), path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["tool"] == "pytest-pseudo"
    assert data["summary"]["functions"] == 4
    assert data["summary"]["new_findings"] == 1
    assert data["summary"]["not_covered"] == 1
    num = next(f for f in data["functions"] if f["function"] == "num")
    assert num["new"] is True
    assert num["mutants"][0]["status"] == "survived"
    assert num["line"] == 4


def test_sarif_report(tmp_path: Path) -> None:
    path = tmp_path / "r.sarif"
    sarif.write(_summary(), path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["version"] == "2.1.0"
    run = data["runs"][0]
    assert [r["id"] for r in run["tool"]["driver"]["rules"]] == ["PSEUDO001", "PSEUDO002"]
    results = {r["ruleId"]: r for r in run["results"]}
    assert results["PSEUDO001"]["baselineState"] == "new"
    assert results["PSEUDO002"]["baselineState"] == "unchanged"
    assert results["PSEUDO001"]["ruleIndex"] == 0
    loc = results["PSEUDO001"]["locations"][0]["physicalLocation"]
    assert loc == {"artifactLocation": {"uri": "pkg/m.py"}, "region": {"startLine": 4}}
