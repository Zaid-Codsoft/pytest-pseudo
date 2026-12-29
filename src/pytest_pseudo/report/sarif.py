"""SARIF 2.1.0 output for GitHub code scanning and other SARIF viewers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import __version__
from ..classify import Verdict
from . import Summary

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
INFO_URI = "https://github.com/Zaid-Codsoft/pytest-pseudo"

RULES: dict[Verdict, dict[str, Any]] = {
    Verdict.PSEUDO: {
        "id": "PSEUDO001",
        "name": "PseudoTestedFunction",
        "shortDescription": {"text": "Tests still pass when the function body is replaced"},
        "fullDescription": {
            "text": "Every test that runs this function still passes after its body is "
            "replaced with a trivial one, so no test checks what it does."
        },
        "helpUri": f"{INFO_URI}#what-the-verdicts-mean",
        "defaultConfiguration": {"level": "warning"},
    },
    Verdict.PARTIAL: {
        "id": "PSEUDO002",
        "name": "PartiallyTestedFunction",
        "shortDescription": {"text": "Some trivial replacements of the function go unnoticed"},
        "fullDescription": {
            "text": "Tests catch some trivial replacement bodies but not others, for example "
            "returning True is caught but returning False is not."
        },
        "helpUri": f"{INFO_URI}#what-the-verdicts-mean",
        "defaultConfiguration": {"level": "note"},
    },
}


def build(summary: Summary) -> dict[str, Any]:
    rule_ids = [RULES[v]["id"] for v in (Verdict.PSEUDO, Verdict.PARTIAL)]
    results = []
    for r in summary.findings:
        rule = RULES[r.verdict]
        results.append(
            {
                "ruleId": rule["id"],
                "ruleIndex": rule_ids.index(rule["id"]),
                "level": rule["defaultConfiguration"]["level"],
                "message": {"text": f"{r.message}. {r.hint}"},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": r.target.relpath},
                            "region": {"startLine": r.target.lineno},
                        }
                    }
                ],
                "partialFingerprints": {"pseudoFunction/v1": r.target.fingerprint},
                "baselineState": "new" if r.new else "unchanged",
            }
        )
    return {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "pytest-pseudo",
                        "version": __version__,
                        "informationUri": INFO_URI,
                        "rules": [RULES[Verdict.PSEUDO], RULES[Verdict.PARTIAL]],
                    }
                },
                "results": results,
            }
        ],
    }


def write(summary: Summary, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build(summary), indent=2) + "\n", encoding="utf-8")
