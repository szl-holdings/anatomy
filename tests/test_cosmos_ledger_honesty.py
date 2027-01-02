# SPDX-License-Identifier: Apache-2.0
"""Cosmos must not treat a failed or empty ledger proxy as a live ledger."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "cosmos_ledger_observation.mjs"


class CosmosLedgerHonestyTests(unittest.TestCase):
    def test_cosmos_poll_uses_ledger_observation_helper(self) -> None:
        app = (ROOT / "spaces/cosmos/app.js").read_text(encoding="utf-8")
        helper = (ROOT / "spaces/cosmos/ledger-observation.js").read_text(encoding="utf-8")
        self.assertIn("interpretLedgerObservation", app)
        self.assertIn("getLedgerResponse", app)
        self.assertNotIn("LIVE ledger reachable", app)
        self.assertIn("UNAVAILABLE", helper)
        self.assertNotIn("LIVE ledger reachable", helper)

    def test_empty_failed_and_unavailable_ledgers_are_not_live(self) -> None:
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required to execute the ledger helper")
        result = subprocess.run(
            [node, str(HARNESS)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout), {"ok": True})


if __name__ == "__main__":
    unittest.main()
