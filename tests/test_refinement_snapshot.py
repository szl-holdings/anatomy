"""Regression tests for coherent, fail-closed refinement responses."""
import unittest
from unittest.mock import patch

import server

# The runtime extends the global artifact inventory on import. Isolate that
# production initialization from the other server-contract unit tests.
with patch.object(server, "ARTIFACT_PATHS", server.ARTIFACT_PATHS):
    from lib import refinement_living_runtime as runtime


class RefinementSnapshotTests(unittest.TestCase):
    def test_pattern_response_uses_one_validated_snapshot(self):
        state = {
            "state": "REVIEW_REQUIRED", "state_sha256": "a" * 64,
            "receipt_count": 1, "pattern_count": 1,
            "handles": [{"id": "refinement:first", "error_code": "FIXTURE_ERROR"}],
        }
        source = {
            "available": True, "source_repository": "szl-holdings/szl-second-brain",
            "source_revision": "b" * 40, "source_path": "data/refinement-patterns.public.json",
        }
        changed = {**state, "state_sha256": "c" * 64, "pattern_count": 0, "handles": []}
        with patch.object(runtime, "load_projection", side_effect=[(state, source), (changed, source)]) as load:
            result = runtime.pattern_payload(None, 50)
        load.assert_called_once_with(runtime.STATE_PATH, runtime.SOURCE_PATH)
        self.assertEqual(result["state_sha256"], state["state_sha256"])
        self.assertEqual(result["returned_count"], result["pattern_count"])
        self.assertEqual(result["handles"], state["handles"])

    def test_unavailable_snapshot_returns_no_handles_or_authority(self):
        with patch.object(runtime, "load_projection", side_effect=OSError("private detail")) as load:
            result = runtime.pattern_payload(None, 50)
        load.assert_called_once_with(runtime.STATE_PATH, runtime.SOURCE_PATH)
        self.assertFalse(result["ready"])
        self.assertEqual(result["state"], "UNAVAILABLE")
        self.assertEqual(result["handles"], [])
        self.assertEqual(result["returned_count"], 0)
        self.assertEqual(result["execution_authority"], "NONE")
        self.assertNotIn("private detail", str(result))


if __name__ == "__main__":
    unittest.main()
