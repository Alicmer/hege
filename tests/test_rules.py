"""Focused rule tests for syntax, security, and hallucination checks."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hege.checks.python_check import check_python
from hege.engine import check_path


class RuleTests(unittest.TestCase):
    def test_syntax_error_is_critical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.py"
            path.write_text("def foo(\n", encoding="utf-8")
            findings = check_python(path)
            self.assertTrue(any(item.rule_id == "syntax-error" for item in findings))
            report = check_path(path)
            self.assertFalse(report.passed)

    def test_unused_import_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unused.py"
            path.write_text("import os\n\ndef ping():\n    return 1\n", encoding="utf-8")
            findings = check_python(path)
            self.assertTrue(any(item.rule_id == "unused-import" for item in findings))

    def test_hallucinated_stdlib_api_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ghost.py"
            path.write_text("import json\n\ndef parse(raw):\n    return json.try_parse(raw)\n", encoding="utf-8")
            findings = check_python(path)
            self.assertTrue(any(item.rule_id == "hallucinated-api" for item in findings))

    def test_verify_false_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tls.py"
            path.write_text(
                "import urllib.request\n\n"
                "def fetch(url):\n"
                "    return urllib.request.urlopen(url, verify=False)\n",
                encoding="utf-8",
            )
            findings = check_python(path)
            self.assertTrue(any(item.rule_id == "insecure-tls" for item in findings))

    def test_own_package_passes(self) -> None:
        package = Path(__file__).resolve().parents[1] / "src" / "hege"
        report = check_path(package)
        blocking = [item for item in report.findings if item.severity in {"critical", "error"}]
        self.assertEqual(blocking, [], msg=blocking)
        self.assertTrue(report.passed, msg=report.reasons)


if __name__ == "__main__":
    unittest.main()
