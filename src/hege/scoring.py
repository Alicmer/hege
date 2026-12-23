"""Turn findings into a score, a pass/fail verdict, and human reasons."""

from __future__ import annotations

from hege.models import SEVERITY_ORDER, Finding

PENALTIES = {
    "critical": 30,
    "error": 16,
    "warning": 2,
    "info": 1,
}

BLOCKING = {"critical", "error"}


def score_findings(findings: list[Finding]) -> int:
    total = 100
    for finding in findings:
        total -= PENALTIES.get(finding.severity, 0)
    return max(0, total)


def verdict(findings: list[Finding], score: int, min_score: int) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    blocking = [item for item in findings if item.severity in BLOCKING]
    if blocking:
        reasons.append(
            f"{len(blocking)} blocking finding(s) "
            f"(critical/error) must be fixed before the code is acceptable."
        )
        for item in sorted(blocking, key=lambda f: (SEVERITY_ORDER[f.severity], f.path, f.line)):
            reasons.append(f"{item.path}:{item.line} [{item.severity}] {item.rule_id}: {item.message}")
    if score < min_score:
        reasons.append(f"Score {score} is below the minimum acceptable score of {min_score}.")
    if not reasons:
        reasons.append(
            f"No blocking findings and score {score} meets the minimum of {min_score}."
        )
        return True, reasons
    return False, reasons
