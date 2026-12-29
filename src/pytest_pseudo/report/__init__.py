"""Report writers: terminal text, JSON and SARIF 2.1.0."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..classify import FunctionResult, Verdict


@dataclass
class Summary:
    """Counts for one run."""

    results: list[FunctionResult]
    duration: float
    tests_run: int
    mutants_run: int
    warnings: list[str] = field(default_factory=list)

    def count(self, verdict: Verdict) -> int:
        return sum(1 for r in self.results if r.verdict is verdict)

    @property
    def findings(self) -> list[FunctionResult]:
        return [r for r in self.results if r.is_finding]

    @property
    def new_findings(self) -> list[FunctionResult]:
        return [r for r in self.findings if r.new]


__all__ = ["Summary"]
