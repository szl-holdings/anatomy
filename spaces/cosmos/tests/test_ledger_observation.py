"""Cosmos ledger observation stays fail-closed for empty or failed proxy bodies."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
HARNESS = REPO / "tests" / "cosmos_ledger_observation.mjs"


class CosmosLedgerObservationTests(unittest.TestCase):
    def test_app_never_labels_an_empty_proxy_body_as_a_live_ledger(self):
        src = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("interpretLedgerObservation", src)
        self.assertNotIn("LIVE ledger reachable", src)

    def test_helper_rejects_legacy_and_unavailable_proxy_bodies(self):
        node = shutil.which("node")
        self.assertIsNotNone(node)
        result = subprocess.run(
            [node, str(HARNESS)],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout), {"ok": True})


if __name__ == "__main__":
    unittest.main()
