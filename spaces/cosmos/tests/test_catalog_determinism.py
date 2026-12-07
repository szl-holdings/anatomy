import hashlib
import json
import unittest

from catalog import Catalog


class CatalogDeterminismTests(unittest.TestCase):
    def test_canonical_snapshot_has_stable_golden_hash(self):
        def fetch(owner, kind):
            return {
                "nodes": [{"id": f"{owner}/{kind}", "kind": kind, "revision": "a" * 40}],
                "observed_at": "2026-12-07T00:00:00+00:00",
                "source_url": f"https://example.test/{owner}/{kind}",
                "truncated": False,
            }

        catalog = Catalog(fetch, clock=lambda: 100.0)
        catalog._refresh()
        catalog.attempt = 100.0
        snapshot = catalog.snapshot()
        canonical = {key: snapshot[key] for key in ("schema_version", "state", "ttl_seconds", "sources", "nodes")}
        encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
        digest = hashlib.sha256(encoded).hexdigest()
        self.assertEqual(digest, "e34b3996d1265adf115a68c778a79727c27229f6743cdbffd887b66cd4de1b34")


if __name__ == "__main__":
    unittest.main()
