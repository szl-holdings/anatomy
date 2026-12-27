# SPDX-License-Identifier: Apache-2.0
"""Offline negative controls for the exact Holographic v7 revision witness.

Standard-library unittest: both global container CI and focused pytest can
execute these checks without a new Python dependency, provider call, or model.
"""
from __future__ import annotations

from pathlib import Path
import unittest
import hashlib
import json
from copy import deepcopy

from scripts.holo_revision_identity import (is_sha40, is_sha256, require_run_revision, build_live_witness_receipt)


class HolographicV7RevisionIdentityTests(unittest.TestCase):
    def test_hf_and_second_brain_revision_strict(self) -> None:
        samples = (
            ("a" * 40, True),
            ("0123456789abcdef" * 2 + "01234567", True),
            ("g" * 40, False),
            ("0" * 40, False),
            ("A" * 40, False),
            ("!" * 40, False),
            ("０" * 40, False),
            ("a" * 39, False),
            ("a" * 40 + "\n", False),
            (["a"] * 40, False),
            (40, False),
            (None, False),
        )
        for candidate, expected in samples:
            with self.subTest(value_type=type(candidate).__name__, expected=expected):
                self.assertIs(is_sha40(candidate), expected)

    def test_candidate_set_digest_strict(self) -> None:
        samples = (
            ("f" * 64, True),
            ("g" * 64, False),
            ("0" * 64, False),
            ("F" * 64, False),
            (" " * 64, False),
            ("f" * 63, False),
            ("f" * 64 + "\n", False),
            (["f"] * 64, False),
            (None, False),
        )
        for candidate, expected in samples:
            with self.subTest(value_type=type(candidate).__name__, expected=expected):
                self.assertIs(is_sha256(candidate), expected)

    def test_live_witness_wires_all_three_strict_checks(self) -> None:
        root = Path(__file__).resolve().parents[1]
        workflow = (
            root / ".github/workflows/holographic-v7-live-witness.yml"
        ).read_text(encoding="utf-8")
        self.assertEqual(
            1,
            workflow.count(
                "from scripts.holo_revision_identity import is_sha40, is_sha256"
            ),
        )
        self.assertEqual(1, workflow.count("assert is_sha40(hf_revision)"))
        self.assertEqual(
            1,
            workflow.count('assert is_sha40(status["second_brain_source_revision"])'),
        )
        self.assertEqual(
            1,
            workflow.count('assert is_sha256(status["candidate_set_sha256"])'),
        )
        self.assertNotIn(
            'assert isinstance(hf_revision, str) and len(hf_revision) == 40',
            workflow,
        )
        self.assertNotIn(
            'assert len(status["second_brain_source_revision"]) == 40',
            workflow,
        )
        self.assertNotIn('assert len(status["candidate_set_sha256"]) == 64', workflow)
        # On PR events only the zero-authority contract job may execute.
        self.assertIn("pull_request:", workflow)
        self.assertIn("if: github.event_name != 'pull_request'", workflow)
        self.assertIn("tests/test_holographic_v7_revision_guard.py", workflow)


class HolographicLiveWitnessReceiptTests(unittest.TestCase):
    run_sha = "a" * 40

    def setUp(self):
        self.source = {
            "source": {"repository":"szl-holdings/anatomy","commit":self.run_sha},
            "deployment":{"hf_revision":"b"*40},
            "alignment_state":"SOURCE_BOUND_DEPLOYMENT",
        }
        self.status = {
            "state":"SOURCE_BOUND_REVIEW_MEMORY",
            "second_brain_source_revision":"c"*40,
            "candidate_set_sha256":"d"*64,
            "candidate_count":151,
            "formula_atlas":{
                "attributed_formula_count":30,"executable_formula_count":21,
                "quant_domain_count":9,"locked_proven_formula_count":8,
                "f_number_to_executable_mapping":"UNKNOWN_NOT_INFERRED",
            },
        }
        self.v7={"state":"SOURCE_BOUND_READ_ONLY"}

    def receipt(self,passed=True,reason="deployment has not converged"):
        return build_live_witness_receipt(expected=self.run_sha,passed=passed,reason=reason,
            source=self.source,status=self.status,v7=self.v7)

    def test_checkout_requires_same_nonzero_revision(self):
        self.assertEqual(require_run_revision(self.run_sha,self.run_sha),self.run_sha)
        for x,y in ((self.run_sha,"b"*40),("0"*40,"0"*40),(None,self.run_sha),
                    (self.run_sha,self.run_sha+"\n"),("main","main")):
            with self.subTest(x=x,y=y), self.assertRaisesRegex(ValueError,"RUN_SOURCE_IDENTITY_MISMATCH"):
                require_run_revision(x,y)

    def test_success_preserves_safe_metadata_and_receipt_digest(self):
        r=self.receipt()
        self.assertEqual("LIVE",r["state"])
        self.assertEqual(self.run_sha,r["observed_source_revision"])
        self.assertEqual("NONE",r["authority"]["training"])
        got=r.pop("receipt_sha256")
        self.assertEqual(got,hashlib.sha256(json.dumps(r,sort_keys=True,separators=(",",":")).encode()).hexdigest())

    def test_moved_main_cannot_claim_live(self):
        self.source["source"]["commit"]="e"*40
        r=self.receipt()
        self.assertEqual("UNAVAILABLE",r["state"])
        self.assertEqual("RECEIPT_IDENTITY_UNVERIFIED",r["failure_reason"])
        self.assertEqual("e"*40,r["observed_source_revision"])
        self.assertTrue(all(x=="NOT_OBSERVED" for x in r["authority"].values()))

    def test_failed_witness_never_claims_authority_even_if_old_data_matches(self):
        for passed in (False,None,"true",1):
            with self.subTest(passed=passed):
                r=self.receipt(passed)
                self.assertEqual("UNAVAILABLE",r["state"])
                self.assertTrue(all(x=="NOT_OBSERVED" for x in r["authority"].values()))

    def test_untrusted_remote_fields_not_copied_to_receipt(self):
        secret="SYNTHETIC-DO-NOT-PRINT"
        self.source["source"]["commit"]=secret
        self.source["deployment"]["hf_revision"]={"raw":secret}
        self.source["alignment_state"]=secret
        self.status["candidate_count"]=True
        self.status["candidate_set_sha256"]=secret
        self.status["second_brain_source_revision"]=secret
        self.status["formula_atlas"]["arbitrary"]=secret
        self.status["formula_atlas"]["quant_domain_count"]=secret
        self.v7["state"]=secret
        r=self.receipt(False,secret)
        self.assertEqual("UNAVAILABLE",r["state"])
        self.assertNotIn(secret,json.dumps(r))
        self.assertEqual("UNVERIFIED",r["failure_reason"])
        self.assertIsNone(r["observed_source_revision"])
        self.assertIsNone(r["candidate_count"])
        self.assertIsNone(r["formula_atlas"]["quant_domain_count"])

    def test_extra_fields_filtered_even_in_live_success(self):
        self.status["formula_atlas"]["extra"]="SYNTHETIC-SECRET"
        r=self.receipt()
        self.assertEqual("LIVE",r["state"])
        self.assertNotIn("SYNTHETIC-SECRET",json.dumps(r))

    def test_missing_and_malformed_objects_yield_safe_failure(self):
        for o in (None, [], "bad", 3, {"source":[],"deployment":None}):
            with self.subTest(o=o):
                r=build_live_witness_receipt(expected=self.run_sha,passed=False,reason=None,
                    source=o,status=o,v7=o)
                self.assertEqual("UNAVAILABLE",r["state"])
                self.assertIsNone(r["observed_hf_revision"])

    def test_zero_identity_or_wrong_formula_count_hold(self):
        for field,value in (("second_brain_source_revision","0"*40),
                            ("candidate_set_sha256","0"*64),("formula_atlas",{})):
            with self.subTest(field=field):
                original=deepcopy(self.status)
                self.status[field]=value
                self.assertEqual("UNAVAILABLE",self.receipt()["state"])
                self.status=original

    def test_workflow_exact_run_binding_and_failure_exit(self):
        text=(Path(__file__).resolve().parents[1]/".github/workflows/holographic-v7-live-witness.yml").read_text()
        self.assertEqual(2,text.count("ref: ${{ github.sha }}"))
        self.assertNotIn("ref: main",text)
        self.assertIn('require_run_revision(os.environ["GITHUB_SHA"], os.environ["CHECKOUT_SHA"])',text)
        self.assertIn("if not __debug__:",text)
        self.assertIn('if receipt["state"] != "LIVE":',text)
        self.assertIn("raise SystemExit(1)",text)
        self.assertIn("if: always()",text)
        self.assertIn("anatomy-holographic-v7-live-witness-pr-{0}",text)
        self.assertIn("github.event.pull_request.number",text)


if __name__ == "__main__":
    unittest.main()
