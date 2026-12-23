"""Human-readable and JSON reports."""

from __future__ import annotations

import json

from hege.models import CheckReport


def format_text(report: CheckReport) -> str:
    verdict = "PASS / 合格" if report.passed else "FAIL / 不合格"
    lines = [
        f"hege quality gate",
        f"target: {report.target}",
        f"files: {report.files_checked}",
        f"languages: {', '.join(report.languages) or '-'}",
        f"score: {report.score}/100 (minimum {report.min_score})",
        f"verdict: {verdict}",
        "",
        "Reasons:",
    ]
    for reason in report.reasons:
        lines.append(f"- {reason}")
    if report.notes:
        lines.append("")
        lines.append("Notes:")
        for note in report.notes:
            lines.append(f"- {note}")
    lines.append("")
    if not report.findings:
        lines.append("Findings: none")
        return "\n".join(lines) + "\n"
    lines.append("Findings:")
    for item in report.findings:
        lines.append(
            f"{item.path}:{item.line}  {item.severity:<8}  {item.rule_id}  {item.message}"
        )
    return "\n".join(lines) + "\n"


def format_json(report: CheckReport) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n"
