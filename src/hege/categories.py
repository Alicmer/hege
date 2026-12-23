"""Group findings into the categories shown on the report card."""

from __future__ import annotations

from collections import defaultdict

from hege.models import SEVERITY_ORDER, Finding

# Display order and bilingual labels. Rule ids map first; leftover findings
# fall back to the checker's own category field.
GROUPS: list[tuple[str, str, str]] = [
    ("placeholder", "Placeholder code", "占位残留"),
    ("swallowed", "Swallowed exceptions", "吞掉异常"),
    ("invented", "Invented names and APIs", "虚构依赖 / 幻觉 API"),
    ("secrets", "Hardcoded secrets", "硬编码密钥"),
    ("syntax", "Syntax / parse", "语法 / 解析"),
    ("security", "Insecure defaults", "不安全默认值"),
    ("reliability", "Error handling", "错误处理"),
    ("complexity", "Complexity", "复杂度"),
    ("maintainability", "Maintainability", "可维护性"),
    ("license", "License", "许可证"),
    ("tests", "Tests", "测试"),
    ("other", "Other", "其他"),
]

RULE_GROUPS: dict[str, str] = {
    "placeholder-todo": "placeholder",
    "placeholder-fixme": "placeholder",
    "placeholder-xxx": "placeholder",
    "placeholder-stub": "placeholder",
    "placeholder-existing-code": "placeholder",
    "placeholder-secret": "placeholder",
    "unimplemented-stub": "placeholder",
    "debug-leftover": "placeholder",
    "swallowed-exception": "swallowed",
    "bare-except": "swallowed",
    "undefined-name": "invented",
    "hallucinated-api": "invented",
    "unresolved-import": "invented",
    "hardcoded-secret": "secrets",
    "hardcoded-aws-key": "secrets",
    "hardcoded-api-token": "secrets",
    "hardcoded-private-key": "secrets",
    "syntax-error": "syntax",
    "decode-error": "syntax",
    "syntax-check-skipped": "syntax",
    "syntax-check-failed": "syntax",
    "insecure-eval": "security",
    "insecure-pickle": "security",
    "insecure-yaml": "security",
    "insecure-tls": "security",
    "insecure-random": "security",
    "shell-injection-risk": "security",
    "sql-injection-risk": "security",
    "unsafe-html": "security",
    "weak-hash": "security",
    "debug-enabled": "security",
    "open-cors": "security",
    "missing-error-handling": "reliability",
    "mutable-default": "reliability",
    "high-complexity": "complexity",
    "deep-nesting": "complexity",
    "long-function": "complexity",
    "unused-import": "maintainability",
    "wildcard-import": "maintainability",
    "type-escape": "maintainability",
    "pasted-gpl-license": "license",
    "pasted-apache-license": "license",
    "pasted-mit-license": "license",
    "copyleft-spdx": "license",
    "no-tests-found": "tests",
    "tests-requested-but-missing": "tests",
    "tests-failed": "tests",
    "tests-skipped": "tests",
    "path-missing": "other",
    "no-source-files": "other",
}

CATEGORY_FALLBACK = {
    "syntax": "syntax",
    "security": "security",
    "reliability": "reliability",
    "complexity": "complexity",
    "maintainability": "maintainability",
    "license": "license",
    "tests": "tests",
    "correctness": "invented",
    "input": "other",
}

GROUP_LABELS = {key: (english, chinese) for key, english, chinese in GROUPS}


def group_key(finding: Finding) -> str:
    if finding.rule_id in RULE_GROUPS:
        return RULE_GROUPS[finding.rule_id]
    return CATEGORY_FALLBACK.get(finding.category, "other")


def grouped_findings(findings: list[Finding]) -> list[tuple[str, str, str, list[Finding]]]:
    buckets: dict[str, list[Finding]] = defaultdict(list)
    for item in findings:
        buckets[group_key(item)].append(item)
    grouped: list[tuple[str, str, str, list[Finding]]] = []
    for key, english, chinese in GROUPS:
        items = buckets.get(key, [])
        items.sort(key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.path, f.line, f.rule_id))
        grouped.append((key, english, chinese, items))
    return grouped


def worst_severity(findings: list[Finding]) -> str | None:
    if not findings:
        return None
    return min(findings, key=lambda item: SEVERITY_ORDER.get(item.severity, 9)).severity
