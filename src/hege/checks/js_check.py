"""JavaScript and TypeScript checks that run locally without paid APIs."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from hege.checks.common import scan_common
from hege.discover import is_test_file
from hege.models import Finding

HELPER = Path(__file__).resolve().parent.parent / "js_syntax.mjs"

IMPORT_RE = re.compile(
    r"""(?mx)
    ^\s*import\s+(?:
        (?P<default>[A-Za-z_$][\w$]*)\s*,?\s*
    )?
    (?:
        \*\s+as\s+(?P<namespace>[A-Za-z_$][\w$]*)
        |
        \{(?P<named>[^}]+)\}
    )?
    \s*from\s*['"][^'"]+['"]
    |
    ^\s*import\s+['"][^'"]+['"]
    |
    ^\s*(?:const|let|var)\s+(?P<require>[A-Za-z_$][\w$]*)\s*=\s*require\s*\(
    """
)

HALLUCINATED_CALLS = [
    (re.compile(r"\bJSON\.tryParse\s*\("), "JSON.tryParse", "JSON.parse"),
    (re.compile(r"\bJSON\.parseSafe\s*\("), "JSON.parseSafe", "JSON.parse"),
    (re.compile(r"\bfs\.readFilePromise\s*\("), "fs.readFilePromise", "fs.promises.readFile"),
    (re.compile(r"\bfs\.readFileAsync\s*\("), "fs.readFileAsync", "fs.promises.readFile"),
    (re.compile(r"\bObject\.extend\s*\("), "Object.extend", "Object.assign"),
    (re.compile(r"\bPromise\.defer\s*\("), "Promise.defer", "new Promise"),
    (re.compile(r"\.contains\s*\("), ".contains()", "includes"),
]

EMPTY_CATCH = re.compile(r"catch\s*(?:\([^)]*\))?\s*\{\s*\}")
SWALLOW_CATCH = re.compile(
    r"catch\s*(?:\([^)]*\))?\s*\{\s*(?:console\.(?:log|error|warn)\([^;]*\);?\s*)?\}"
)


def _display(path: Path, root: Path | None) -> str:
    if root is None:
        return str(path)
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def js_comments(text: str) -> list[tuple[int, str]]:
    comments: list[tuple[int, str]] = []
    i = 0
    n = len(text)
    line = 1
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch in {'"', "'", "`"}:
            quote = ch
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == "\n":
                    line += 1
                if text[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and nxt == "/":
            start = i
            start_line = line
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            comments.append((start_line, text[start:i]))
            continue
        if ch == "/" and nxt == "*":
            start = i
            start_line = line
            i += 2
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                if text[i] == "\n":
                    line += 1
                i += 1
            i = min(n, i + 2)
            comments.append((start_line, text[start:i]))
            continue
        i += 1
    return comments


def strip_js(text: str) -> str:
    """Replace comments and string contents with spaces, keeping newlines."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            out.append("  ")
            i += 2
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("  ")
                i += 2
            continue
        if ch in {'"', "'", "`"}:
            quote = ch
            out.append(" ")
            i += 1
            while i < n:
                if text[i] == "\\":
                    out.append("  " if i + 1 < n else " ")
                    i += 2
                    continue
                if text[i] == quote:
                    out.append(" ")
                    i += 1
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _syntax_check(path: Path, display: str) -> list[Finding]:
    node = shutil.which("node")
    if node is None:
        return [
            Finding(
                rule_id="syntax-check-skipped",
                severity="info",
                path=display,
                line=1,
                message="Node.js is not on PATH, so JavaScript/TypeScript syntax was not parsed.",
                category="syntax",
            )
        ]
    try:
        proc = subprocess.run(
            [node, str(HELPER), str(path)],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [
            Finding(
                rule_id="syntax-check-failed",
                severity="error",
                path=display,
                line=1,
                message=f"Could not run the local syntax checker: {exc}",
                category="syntax",
            )
        ]
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout or "syntax error").strip().splitlines()[0]
        return [
            Finding(
                rule_id="syntax-error",
                severity="critical",
                path=display,
                line=1,
                message=f"JavaScript/TypeScript syntax error: {message}",
                category="syntax",
            )
        ]
    return []


def _imported_names(text: str) -> list[tuple[str, int]]:
    names: list[tuple[str, int]] = []
    for match in IMPORT_RE.finditer(text):
        line = _line_of(text, match.start())
        if match.group("default"):
            names.append((match.group("default"), line))
        if match.group("namespace"):
            names.append((match.group("namespace"), line))
        if match.group("require"):
            names.append((match.group("require"), line))
        named = match.group("named")
        if named:
            for part in named.split(","):
                piece = part.strip()
                if not piece:
                    continue
                if " as " in piece:
                    names.append((piece.split(" as ")[-1].strip(), line))
                else:
                    names.append((piece.split(":")[0].strip(), line))
    return names


def _name_used(stripped: str, name: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", stripped) is not None


def check_js(path: Path, root: Path | None = None) -> list[Finding]:
    display = _display(path, root)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return [
            Finding(
                rule_id="decode-error",
                severity="error",
                path=display,
                line=1,
                message="File is not valid UTF-8 text.",
                category="syntax",
            )
        ]

    findings = scan_common(path, text, display, comments=js_comments(text))
    findings.extend(_syntax_check(path, display))
    stripped = strip_js(text)
    test_file = is_test_file(path)

    for name, line in _imported_names(text):
        # The import line itself contains the name once; require a later use.
        uses = len(re.findall(rf"\b{re.escape(name)}\b", stripped))
        if uses <= 1:
            findings.append(
                Finding(
                    rule_id="unused-import",
                    severity="warning",
                    path=display,
                    line=line,
                    message=f"Imported name {name!r} is unused.",
                    category="maintainability",
                )
            )

    for pattern, label, suggestion in HALLUCINATED_CALLS:
        for match in pattern.finditer(stripped):
            findings.append(
                Finding(
                    rule_id="hallucinated-api",
                    severity="error",
                    path=display,
                    line=_line_of(text, match.start()),
                    message=f"{label} is not a standard API. Did you mean {suggestion}?",
                    category="correctness",
                )
            )

    for match in EMPTY_CATCH.finditer(stripped):
        findings.append(
            Finding(
                rule_id="swallowed-exception",
                severity="error",
                path=display,
                line=_line_of(text, match.start()),
                message="Empty catch block swallows the failure.",
                category="reliability",
            )
        )

    insecure_patterns = [
        (re.compile(r"\beval\s*\("), "insecure-eval", "critical", "eval executes dynamic code."),
        (re.compile(r"\bnew\s+Function\s*\("), "insecure-eval", "critical", "new Function executes dynamic code."),
        (re.compile(r"\.innerHTML\s*="), "unsafe-html", "error", "Assigning innerHTML can introduce XSS."),
        (
            re.compile(r"rejectUnauthorized\s*:\s*false"),
            "insecure-tls",
            "error",
            "TLS certificate verification is disabled.",
        ),
        (
            re.compile(r"Access-Control-Allow-Origin['\"]?\s*[:=]\s*['\"]\*['\"]"),
            "open-cors",
            "warning",
            "CORS is opened to every origin.",
        ),
        (
            re.compile(r"child_process|execSync\s*\(|exec\s*\("),
            "shell-injection-risk",
            "warning",
            "Process execution needs a careful argument list, not a constructed shell string.",
        ),
    ]
    for pattern, rule_id, severity, message in insecure_patterns:
        for match in pattern.finditer(stripped):
            findings.append(
                Finding(
                    rule_id=rule_id,
                    severity=severity,
                    path=display,
                    line=_line_of(text, match.start()),
                    message=message,
                    category="security",
                )
            )

    if re.search(r"\bas\s+any\b", text) or "@ts-ignore" in text or "@ts-nocheck" in text:
        line = 1
        for idx, raw in enumerate(text.splitlines(), start=1):
            if "as any" in raw or "@ts-ignore" in raw or "@ts-nocheck" in raw:
                line = idx
                break
        findings.append(
            Finding(
                rule_id="type-escape",
                severity="warning",
                path=display,
                line=line,
                message="Type escape hatch (as any / ts-ignore) hides mistakes instead of fixing them.",
                category="maintainability",
            )
        )

    if not test_file:
        for match in re.finditer(r"\bJSON\.parse\s*\(", stripped):
            # If the parse is inside a try, a nearby 'try' on the same function is a weak signal.
            window_start = max(0, match.start() - 200)
            window = stripped[window_start:match.start()]
            if "try" not in window:
                findings.append(
                    Finding(
                        rule_id="missing-error-handling",
                        severity="warning",
                        path=display,
                        line=_line_of(text, match.start()),
                        message="JSON.parse is not wrapped in nearby error handling.",
                        category="reliability",
                    )
                )

    # Nesting depth from braces, ignoring strings/comments already stripped.
    depth = 0
    max_depth = 0
    for ch in stripped:
        if ch == "{":
            depth += 1
            max_depth = max(max_depth, depth)
        elif ch == "}":
            depth = max(0, depth - 1)
    if max_depth > 10:
        findings.append(
            Finding(
                rule_id="deep-nesting",
                severity="warning",
                path=display,
                line=1,
                message=f"Brace nesting reaches depth {max_depth}.",
                category="complexity",
            )
        )

    if not test_file and re.search(r"\bconsole\.log\s*\(", stripped):
        line = _line_of(text, re.search(r"\bconsole\.log\s*\(", stripped).start())  # type: ignore[union-attr]
        findings.append(
            Finding(
                rule_id="debug-leftover",
                severity="info",
                path=display,
                line=line,
                message="console.log leftover is often unfinished generated code.",
                category="maintainability",
            )
        )

    return _dedupe(findings)


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, int, str]] = set()
    unique: list[Finding] = []
    for item in findings:
        key = (item.rule_id, item.path, item.line, item.message)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique
