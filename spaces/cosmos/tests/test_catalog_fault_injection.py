import unittest
from unittest.mock import patch

from catalog import Catalog, public_stream


class FaultInjectionTests(unittest.TestCase):
    def test_timeout_and_http_failure_are_partial_then_stale(self):
        clock = [10.0]
        failing = {"model": False}

        def fetch(owner, kind):
            if kind == "model" and failing["model"]:
                raise TimeoutError("upstream timeout")
            return {
                "nodes": [{"id": f"{owner}/{kind}", "kind": kind}],
                "observed_at": "2026-12-07T00:00:00+00:00",
                "source_url": f"https://example.test/{owner}/{kind}",
                "truncated": False,
            }

        catalog = Catalog(fetch, clock=lambda: clock[0])
        catalog._refresh()
        catalog.attempt = clock[0]
        self.assertEqual(catalog.snapshot()["state"], "FRESH")

        failing["model"] = True
        clock[0] += 121
        catalog._refresh()
        catalog.attempt = clock[0]
        snapshot = catalog.snapshot()
        self.assertEqual(snapshot["state"], "PARTIAL")
        states = {(source["owner"], source["kind"]): source["state"] for source in snapshot["sources"]}
        self.assertEqual(states[("SZLHOLDINGS", "model")], "STALE")
        self.assertEqual(states[("SZLHOLDINGS", "space")], "FRESH")
        self.assertEqual(states[("betterwithage", "dataset")], "FRESH")
        self.assertTrue(all(node["observation_state"] == "STALE" for node in snapshot["nodes"] if node["kind"] == "model"))

    def test_malformed_upstream_payload_is_rejected_without_claiming_fresh(self):
        class Reply:
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self, _limit=-1):
                return b"{malformed"

        with patch("catalog.urlopen", lambda *args, **kwargs: Reply()):
            with self.assertRaises(ValueError):
                public_stream("SZLHOLDINGS", "space")

        catalog = Catalog(lambda owner, kind: public_stream(owner, kind))
        with patch("catalog.urlopen", lambda *args, **kwargs: Reply()):
            catalog._refresh()
        catalog.attempt = catalog.clock()
        snapshot = catalog.snapshot()
        self.assertEqual(snapshot["state"], "UNAVAILABLE")
        self.assertTrue(all(source["state"] == "UNAVAILABLE" for source in snapshot["sources"]))


if __name__ == "__main__":
    unittest.main()
