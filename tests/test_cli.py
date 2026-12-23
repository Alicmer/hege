"""CLI exit codes and JSON output."""

from __future__ import annotations

import json
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from hege.cli import main

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"


class CliTests(unittest.TestCase):
    def test_cli_fails_on_bad_sample(self) -> None:
        with patch("sys.stdout", new=StringIO()) as stdout:
            code = main([str(SAMPLES / "bad_ai_style.py")])
        self.assertEqual(code, 1)
        self.assertIn("FAIL", stdout.getvalue())

    def test_cli_passes_on_good_sample(self) -> None:
        with patch("sys.stdout", new=StringIO()) as stdout:
            code = main([str(SAMPLES / "acceptable.py")])
        self.assertEqual(code, 0)
        self.assertIn("PASS", stdout.getvalue())

    def test_cli_json_report(self) -> None:
        with patch("sys.stdout", new=StringIO()) as stdout:
            code = main(["--json", str(SAMPLES / "acceptable.py")])
        self.assertEqual(code, 0)
        payload = json.loads(stdout.getvalue())
        self.assertTrue(payload["passed"])
        self.assertIn("score", payload)
        self.assertIn("findings", payload)

    def test_missing_path_returns_2(self) -> None:
        with patch("sys.stdout", new=StringIO()):
            code = main(["/no/such/hege-path"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
