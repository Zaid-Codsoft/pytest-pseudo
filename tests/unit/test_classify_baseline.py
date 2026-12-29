from __future__ import annotations

from pathlib import Path

import pytest

from pytest_pseudo import baseline
from pytest_pseudo.classify import Verdict, classify
from pytest_pseudo.planner import plan
from pytest_pseudo.runner import MutantResult, MutantStatus
from pytest_pseudo.targets import find_targets

SOURCE = "def flag(x: int) -> bool:\n    return x > 0\n\ndef skip(x):  # pseudo: skip\n    return x\n"


def _target(name: str):
    return next(t for t in find_targets(Path("m.py"), "m.py", None, source=SOURCE) if t.qualname == name)


def _run(statuses, tests=("t::a",)):
    target = _target("flag")
    mutants = plan(target)
    keys = {i: f"k{i}" for i in range(len(mutants))}
    results = {f"k{i}": MutantResult(f"k{i}", s, 0.1, "boom\nlast line") for i, s in enumerate(statuses)}
    return classify(target, mutants, list(tests), results, keys)


@pytest.mark.parametrize(
    ("statuses", "verdict"),
    [
        ([MutantStatus.KILLED, MutantStatus.KILLED], Verdict.TESTED),
        ([MutantStatus.KILLED, MutantStatus.TIMEOUT], Verdict.TESTED),
        ([MutantStatus.SURVIVED, MutantStatus.SURVIVED], Verdict.PSEUDO),
        ([MutantStatus.KILLED, MutantStatus.SURVIVED], Verdict.PARTIAL),
        ([MutantStatus.KILLED, MutantStatus.ERROR], Verdict.ERROR),
        ([MutantStatus.NOT_APPLIED, MutantStatus.KILLED], Verdict.ERROR),
    ],
)
def test_verdicts(statuses, verdict) -> None:
    assert _run(statuses).verdict is verdict


def test_messages_and_hints() -> None:
    pseudo = _run([MutantStatus.SURVIVED, MutantStatus.SURVIVED])
    assert pseudo.message == "tests still pass when flag returns True or returns False"
    assert "t::a" in pseudo.hint
    assert pseudo.is_finding
    partial = _run([MutantStatus.KILLED, MutantStatus.SURVIVED])
    assert partial.message == "tests catch flag when it returns True, but not when it returns False"
    assert "returns False" in partial.hint
    error = _run([MutantStatus.KILLED, MutantStatus.ERROR])
    assert error.reason == "last line"
    assert error.message.startswith("could not check flag")
    assert error.hint == ""
    assert not _run([MutantStatus.KILLED, MutantStatus.KILLED]).is_finding
    assert "installed copy" in _run([MutantStatus.NOT_APPLIED, MutantStatus.KILLED]).reason


def test_not_covered_skipped_and_missing_results() -> None:
    assert _run([MutantStatus.KILLED, MutantStatus.KILLED], tests=()).verdict is Verdict.NOT_COVERED
    skipped = classify(_target("skip"), [], [], {}, {})
    assert skipped.verdict is Verdict.SKIPPED
    assert skipped.message == "skipped: skip comment"
    target = _target("flag")
    no_mutants = classify(target, [], ["t::a"], {}, {})
    assert no_mutants.verdict is Verdict.SKIPPED
    missing = classify(target, plan(target), ["t::a"], {}, {0: "a", 1: "b"})
    assert missing.verdict is Verdict.ERROR


def test_baseline_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "base.json"
    assert baseline.load(path) == set()
    pseudo = _run([MutantStatus.SURVIVED, MutantStatus.SURVIVED])
    tested = _run([MutantStatus.KILLED, MutantStatus.KILLED])
    assert baseline.write(path, [pseudo, tested]) == 1
    known = baseline.load(path)
    assert known == {pseudo.target.fingerprint}
    baseline.mark_new([pseudo], known)
    assert pseudo.new is False


@pytest.mark.parametrize("content", ["not json", '{"version": 99}', '{"version": 1, "findings": 3}'])
def test_bad_baseline(tmp_path: Path, content: str) -> None:
    path = tmp_path / "b.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(baseline.BaselineError):
        baseline.load(path)
