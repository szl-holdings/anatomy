import io
import json
import threading
import unittest
from unittest.mock import patch

from catalog import Catalog, TTL, public_stream


class Reply(io.BytesIO):
    headers = {}


class PublicCatalogTests(unittest.TestCase):
    def test_public_allowlist_and_no_authorization(self):
        rows = [{"id": "betterwithage/public", "private": False, "sha": "a" * 40, "runtime": {"stage": "RUNNING", "sha": "b" * 40}},
                {"id": "betterwithage/secret", "private": True},
                {"id": "betterwithage/unknown"}, {"id": "other/public", "private": False},
                {"id": "betterwithage/x\" onclick=evil", "private": False}]
        def request(req, timeout):
            self.assertNotIn("Authorization", req.headers)
            self.assertEqual(timeout, 8)
            return Reply(json.dumps(rows).encode())
        with patch("catalog.urlopen", request):
            result = public_stream("betterwithage", "space")
        self.assertEqual(len(result["nodes"]), 1)
        self.assertEqual(result["nodes"][0]["runtime_stage"], "RUNNING")
        self.assertEqual(result["nodes"][0]["runtime_revision"], "b" * 40)
        self.assertEqual(result["nodes"][0]["revision_relation"], "MISMATCH")
        self.assertEqual(result["nodes"][0]["revision_url"], "https://huggingface.co/spaces/betterwithage/public/tree/" + "a" * 40)
        self.assertEqual(result["nodes"][0]["url"], "https://huggingface.co/spaces/betterwithage/public")

    def test_invalid_revision_duplicate_and_non_space_runtime(self):
        rows = [None, {"id": "SZLHOLDINGS/model", "private": False, "sha": "../bad", "runtime": {"sha": "b" * 40}},
                {"id": "SZLHOLDINGS/model", "private": False}, {"id": "SZLHOLDINGS/other", "private": False, "sha": "c" * 40}]
        with patch("catalog.urlopen", lambda *a, **k: Reply(json.dumps(rows).encode())):
            result = public_stream("SZLHOLDINGS", "model")
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["nodes"]), 2)
        self.assertIsNone(result["nodes"][0]["revision_url"])
        self.assertIsNone(result["nodes"][0]["runtime_revision"])
        self.assertEqual(result["nodes"][0]["revision_relation"], "NOT_APPLICABLE")
        self.assertTrue(result["nodes"][1]["revision_url"].endswith("c" * 40))
        with self.assertRaises(ValueError):
            public_stream("other", "model")

    def test_failure_retains_explicitly_stale_observation(self):
        now = [1.0]
        fail = [False]
        def fetch(owner, kind):
            if fail[0]:
                raise RuntimeError("do not leak token or body")
            return {"nodes": [{"id": owner+kind}], "observed_at": "then", "truncated": False}
        c = Catalog(fetch, lambda: now[0])
        c._refresh()
        c.attempt = now[0]
        self.assertEqual(c.snapshot()["state"], "FRESH")
        now[0] += TTL + 1
        fail[0] = True
        c._refresh()
        c.attempt = now[0]
        result = c.snapshot()
        self.assertEqual(result["state"], "PARTIAL")
        self.assertTrue(all(n["observation_state"] == "STALE" for n in result["nodes"]))
        self.assertNotIn("do not leak", json.dumps(result))

    def test_single_flight_and_empty_boot(self):
        entered = threading.Event()
        release = threading.Event()
        calls = []
        def fetch(owner, kind):
            calls.append((owner, kind))
            entered.set()
            release.wait(2)
            return {"nodes": [], "truncated": False}
        c = Catalog(fetch)
        done = threading.Event()
        original_refresh = c._refresh
        def refresh():
            try:
                original_refresh()
            finally:
                done.set()
        c._refresh = refresh
        try:
            first = c.snapshot()
            self.assertEqual(first["state"], "UNAVAILABLE")
            self.assertTrue(first["refreshing"])
            self.assertTrue(entered.wait(2))
            for _ in range(20):
                c.snapshot()
            self.assertLessEqual(len(calls), 6)
        finally:
            release.set()
            self.assertTrue(done.wait(5))
        self.assertEqual(len(calls), 6)

    def test_partial_catalog_never_claims_complete(self):
        c = Catalog(lambda o, k: {"nodes": [], "truncated": True})
        c._refresh()
        c.attempt = c.clock()
        self.assertEqual(c.snapshot()["state"], "PARTIAL")
        self.assertTrue(all(s["truncated"] for s in c.snapshot()["sources"]))

    def test_removals_replace_previous_public_list(self):
        c = Catalog(lambda o, k: {"nodes": [{"id": o+k}], "truncated": False})
        c._refresh()
        c.fetch = lambda o, k: {"nodes": [], "truncated": False}
        c._refresh()
        c.attempt = c.clock()
        self.assertEqual(c.snapshot()["nodes"], [])


if __name__ == "__main__":
    unittest.main()
