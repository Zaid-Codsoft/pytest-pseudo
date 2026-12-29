"""Turn mutant outcomes into one verdict per function."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum

from .planner import Mutant
from .runner import MutantResult, MutantStatus
from .targets import Target


class Verdict(str, Enum):
    TESTED = "tested"
    PSEUDO = "pseudo"
    PARTIAL = "partial"
    NOT_COVERED = "not_covered"
    SKIPPED = "skipped"
    ERROR = "error"


FINDING_VERDICTS = frozenset({Verdict.PSEUDO, Verdict.PARTIAL})


@dataclass
class MutantOutcome:
    mutant: Mutant
    status: MutantStatus
    detail: str = ""


@dataclass
class FunctionResult:
    target: Target
    verdict: Verdict
    tests: list[str] = field(default_factory=list)
    mutants: list[MutantOutcome] = field(default_factory=list)
    reason: str = ""
    new: bool = True

    @property
    def is_finding(self) -> bool:
        return self.verdict in FINDING_VERDICTS

    @property
    def surviving(self) -> list[MutantOutcome]:
        return [m for m in self.mutants if m.status is MutantStatus.SURVIVED]

    @property
    def message(self) -> str:
        """One line a developer can act on."""
        name = self.target.qualname
        if self.verdict is Verdict.PSEUDO:
            what = " or ".join(m.mutant.description for m in self.surviving)
            return f"tests still pass when {name} {what}"
        if self.verdict is Verdict.PARTIAL:
            caught = ", ".join(
                m.mutant.description for m in self.mutants if m.status is not MutantStatus.SURVIVED
            )
            missed = ", ".join(m.mutant.description for m in self.surviving)
            return f"tests catch {name} when it {caught}, but not when it {missed}"
        if self.verdict is Verdict.NOT_COVERED:
            return f"no passing test runs {name}"
        if self.verdict is Verdict.SKIPPED:
            return f"skipped: {self.reason}"
        if self.verdict is Verdict.ERROR:
            return f"could not check {name}: {self.reason}"
        return f"tests notice when {name} breaks"

    @property
    def hint(self) -> str:
        """How to fix a finding."""
        if self.verdict is Verdict.PSEUDO:
            return (
                f"Add an assertion on the exact result or side effect of {self.target.qualname} "
                f"in one of: {', '.join(self.tests[:3])}"
            )
        if self.verdict is Verdict.PARTIAL:
            missed = ", ".join(m.mutant.description for m in self.surviving)
            return f"Add a test case where the expected behaviour differs from: it {missed}"
        return ""


def classify(
    target: Target,
    mutants: Sequence[Mutant],
    tests: Sequence[str],
    results: dict[str, MutantResult],
    key_for: dict[int, str],
) -> FunctionResult:
    """Decide the verdict for one function from the results of its mutants."""
    if target.skip_reason:
        return FunctionResult(target, Verdict.SKIPPED, reason=target.skip_reason)
    if not mutants:
        return FunctionResult(target, Verdict.SKIPPED, reason="no replacement body differs from the original")
    if not tests:
        return FunctionResult(target, Verdict.NOT_COVERED)

    outcomes = []
    for index, mutant in enumerate(mutants):
        result = results.get(key_for[index])
        if result is None:
            outcomes.append(MutantOutcome(mutant, MutantStatus.ERROR, "mutant was not run"))
        else:
            outcomes.append(MutantOutcome(mutant, result.status, result.detail))

    statuses = [o.status for o in outcomes]
    base = FunctionResult(target, Verdict.TESTED, tests=list(tests), mutants=outcomes)
    if MutantStatus.NOT_APPLIED in statuses:
        base.verdict = Verdict.ERROR
        base.reason = (
            "the tests imported this module from somewhere else (an installed copy?); "
            "install the project in editable mode"
        )
        return base
    survived = statuses.count(MutantStatus.SURVIVED)
    detected = sum(s in (MutantStatus.KILLED, MutantStatus.TIMEOUT) for s in statuses)
    if survived and survived == len(statuses):
        base.verdict = Verdict.PSEUDO
    elif survived:
        base.verdict = Verdict.PARTIAL
    elif detected == len(statuses):
        base.verdict = Verdict.TESTED
    else:
        base.verdict = Verdict.ERROR
        first = next(o for o in outcomes if o.status is MutantStatus.ERROR)
        base.reason = first.detail.strip().splitlines()[-1] if first.detail.strip() else "test run failed"
    return base
