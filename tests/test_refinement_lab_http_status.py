# SPDX-License-Identifier: Apache-2.0
"""Require the refinement lab to honor HTTP status before painting state."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "refinement_lab_http_status.mjs"


class RefinementLabHttpStatusTests(unittest.TestCase):
    def test_source_checks_response_ok_before_parsing_state(self) -> None:
        js = (ROOT / "refinement-lab.js").read_text(encoding="utf-8")
        self.assertIn("response.ok", js)
        self.assertIn("UNAVAILABLE (", js)

    def test_non_ok_responses_render_unavailable_status(self) -> None:
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required to execute the refinement lab")
        result = subprocess.run(
            [node, str(HARNESS)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["statusFailure"], "UNAVAILABLE (503)")
        self.assertEqual(report["statusFailureCards"], 0)
        self.assertEqual(report["patternsFailure"], "UNAVAILABLE (502)")
        self.assertEqual(report["patternsFailureCards"], 0)
        self.assertIn("REVIEW_REQUIRED", report["success"])
        self.assertEqual(report["successCards"], 1)


if __name__ == "__main__":
    unittest.main()
