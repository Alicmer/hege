"""Shared text checks that apply to every supported language."""

from __future__ import annotations

import io
import re
import tokenize
from pathlib import Path

from hege.models import Finding

PLACEHOLDER_PATTERNS = [
    (re.compile(r"\bTODO\b"), "placeholder-todo", "Placeholder TODO left in the source."),
    (re.compile(r"\bFIXME\b"), "placeholder-fixme", "Placeholder FIXME left in the source."),
    (re.compile(r"\bXXX\b"), "placeholder-xxx", "Placeholder XXX marker left in the source."),
    (
        re.compile(r"your code here|implement (this|me|later)|rest of (the )?code", re.I),
        "placeholder-stub",
        "Stub text that usually means the implementation was left unfinished.",
    ),
    (
        re.compile(r"\.\.\.\s*existing code\s*\.\.\.|rest of the existing code", re.I),
        "placeholder-existing-code",
        "Chat-style '... existing code ...' placeholder was left in the file.",
    ),
    (
        re.compile(r"your-api-key-here|YOUR_API_KEY|REPLACE_ME|changeme", re.I),
        "placeholder-secret",
        "Placeholder credential value was left in the source.",
    ),
]

SECRET_PATTERNS = [
    (
        re.compile(r"""(?i)(api[_-]?key|secret|password|token|passwd)\s*[:=]\s*['"][^'"]{8,}['"]"""),
        "hardcoded-secret",
        "Possible hardcoded secret assigned in source.",
    ),
    (
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "hardcoded-aws-key",
        "String looks like an AWS access key id.",
    ),
    (
        re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
        "hardcoded-api-token",
        "String looks like a live API token.",
    ),
    (
        re.compile(r"-----BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----"),
        "hardcoded-private-key",
        "Private key material is embedded in the source.",
    ),
]

LICENSE_MARKERS = [
    (
        re.compile(r"GNU GENERAL PUBLIC LICENSE", re.I),
        "pasted-gpl-license",
        "A full GPL license text appears inside a source file; review provenance and compatibility.",
    ),
    (
        re.compile(r"Apache License\s+Version 2\.0", re.I),
        "pasted-apache-license",
        "A full Apache license text appears inside a source file; review provenance.",
    ),
    (
        re.compile(r"Permission is hereby granted, free of charge, to any person obtaining a copy"),
        "pasted-mit-license",
        "A full MIT license text appears inside a source file; review provenance.",
    ),
]

SPDX_COPYLEFT = re.compile(r"SPDX-License-Identifier:\s*(A?GPL|LGPL)[^\s]*", re.I)


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def python_comments(text: str) -> list[tuple[int, str]]:
    comments: list[tuple[int, str]] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for token in tokens:
            if token.type == tokenize.COMMENT:
                comments.append((token.start[0], token.string))
    except tokenize.TokenError:
        for index, line in enumerate(text.splitlines(), start=1):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                comments.append((index, stripped))
    return comments


def scan_comment_markers(display: str, comments: list[tuple[int, str]]) -> list[Finding]:
    findings: list[Finding] = []
    for line, comment in comments:
        for pattern, rule_id, message in PLACEHOLDER_PATTERNS:
            if pattern.search(comment):
                findings.append(
                    Finding(
                        rule_id=rule_id,
                        severity="warning",
                        path=display,
                        line=line,
                        message=message,
                        category="maintainability",
                    )
                )
        for pattern, rule_id, message in LICENSE_MARKERS:
            if pattern.search(comment):
                findings.append(
                    Finding(
                        rule_id=rule_id,
                        severity="warning",
                        path=display,
                        line=line,
                        message=message,
                        category="license",
                    )
                )
        match = SPDX_COPYLEFT.search(comment)
        if match:
            findings.append(
                Finding(
                    rule_id="copyleft-spdx",
                    severity="info",
                    path=display,
                    line=line,
                    message=f"Copyleft SPDX identifier {match.group(0)!r} needs a license review.",
                    category="license",
                )
            )
    return findings


def scan_secrets(display: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for pattern, rule_id, message in SECRET_PATTERNS:
        for match in pattern.finditer(text):
            snippet = match.group(0)
            if rule_id == "hardcoded-secret" and re.search(
                r"your-api-key-here|YOUR_API_KEY|REPLACE_ME|changeme", snippet, re.I
            ):
                continue
            findings.append(
                Finding(
                    rule_id=rule_id,
                    severity="critical",
                    path=display,
                    line=_line_of(text, match.start()),
                    message=message,
                    category="security",
                )
            )
    return findings


def scan_common(path: Path, text: str, display: str, comments: list[tuple[int, str]] | None = None) -> list[Finding]:
    findings = scan_secrets(display, text)
    if comments is None and path.suffix.lower() == ".py":
        comments = python_comments(text)
    if comments:
        findings.extend(scan_comment_markers(display, comments))
    return findings
