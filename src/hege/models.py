"""Shared result types for the quality gate."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


SEVERITY_ORDER = {"critical": 0, "error": 1, "warning": 2, "info": 3}


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    path: str
    line: int
    message: str
    category: str
    column: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CheckReport:
    target: str
    passed: bool
    score: int
    min_score: int
    files_checked: int
    files: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    tests_found: list[str] = field(default_factory=list)
    tests_ran: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "passed": self.passed,
            "verdict": "pass" if self.passed else "fail",
            "score": self.score,
            "min_score": self.min_score,
            "files_checked": self.files_checked,
            "files": self.files,
            "languages": self.languages,
            "tests_found": self.tests_found,
            "tests_ran": self.tests_ran,
            "reasons": self.reasons,
            "notes": self.notes,
            "findings": [item.to_dict() for item in self.findings],
        }
