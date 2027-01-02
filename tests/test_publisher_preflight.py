# SPDX-License-Identifier: Apache-2.0
"""Test the actual read-only publisher entry point with no provider requests."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class PublisherPreflight(unittest.TestCase):
    def setUp(self):
        self.api = Mock(spec=["whoami", "repo_info"])
        self.api.whoami.return_value = {"name": "member", "orgs": [{"name": "SZLHOLDINGS"}]}
        self.api.repo_info.return_value = SimpleNamespace(id="SZLHOLDINGS/anatomy", private=False)
        fake = ModuleType("huggingface_hub")
        fake.HfApi = Mock(return_value=self.api)
        fake.CommitOperationAdd = Mock(side_effect=AssertionError("preflight must never write"))
        self.client = fake.HfApi
        path = Path(__file__).resolve().parents[1] / "scripts/check_hf_publisher.py"
        spec = importlib.util.spec_from_file_location("_read_only_check", path)
        self.cli = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", sys.path.copy()), patch.dict(sys.modules, {"huggingface_hub": fake}):
            sys.modules.pop("sync_hf_creator_profile", None)
            spec.loader.exec_module(self.cli)

    def run_check(self, token="fixture", repo="szl-holdings/anatomy", ref="refs/heads/main"):
        messages = io.StringIO()
        with patch.dict(os.environ, {"HF_TOKEN": token, "GITHUB_REPOSITORY": repo, "GITHUB_REF": ref}, clear=True), \
                contextlib.redirect_stdout(messages), contextlib.redirect_stderr(messages):
            result = self.cli.main()
        return result, messages.getvalue()

    def test_read_only_org_or_member(self):
        for identity in ({"name": "szlholdings"}, self.api.whoami.return_value):
            with self.subTest(identity=identity):
                self.api.whoami.return_value = identity
                self.assertEqual(self.run_check()[0], 0)
                self.api.repo_info.assert_called_once_with(repo_id="SZLHOLDINGS/anatomy", repo_type="space")
                self.api.reset_mock()

    def test_no_credential_no_client(self):
        for token in ("", " "):
            self.assertEqual(self.run_check(token)[0], 1)
        self.client.assert_not_called()

    def test_wrong_or_invalid_identity(self):
        for identity in (None, {}, {"name": "other"}, {"name": 1}, {"name": "member", "orgs": [None]}):
            self.api.whoami.return_value = identity
            self.assertEqual(self.run_check()[0], 1)
        self.api.repo_info.assert_not_called()

    def test_rejected_identity_and_transport(self):
        for status in (401, 403, 429, 503):
            exc = RuntimeError("do not print fixture data")
            exc.response = SimpleNamespace(status_code=status)
            self.api.whoami.side_effect = exc
            result, message = self.run_check()
            self.assertEqual(result, 1)
            self.assertIn("AUTH_UNAVAILABLE" if status in (401, 403) else "PREFLIGHT_UNAVAILABLE", message)
            self.assertNotIn("fixture", message)
        self.api.repo_info.assert_not_called()

    def test_destination_fails_closed(self):
        for repo, private in (("wrong", False), ("SZLHOLDINGS/anatomy", True), ("SZLHOLDINGS/anatomy", None)):
            self.api.repo_info.return_value = SimpleNamespace(id=repo, private=private)
            self.assertEqual(self.run_check()[0], 1)

    def test_credentials_and_step_order(self):
        workflow = Path(".github/workflows/hf-sync.yml").read_text()
        steps = workflow.split("      - name: ")
        self.assertNotIn("HF_TOKEN", steps[0])
        indices = [i for i, step in enumerate(steps) if "secrets.HF_TOKEN" in step]
        self.assertEqual(len(indices), 2)
        first, last = indices
        self.assertIn("python -I -B scripts/check_hf_publisher.py", steps[first])
        self.assertIn("python scripts/sync_hf_creator_profile.py", steps[last])
        self.assertIn("materialize_second_brain.py --output", "".join(steps[first + 1:last]))
        self.assertIn("pytest -q", "".join(steps[first + 1:last]))

    def test_wrong_ref_or_repository_fails_before_client(self):
        for kw in ({"repo": "another/anatomy"}, {"ref": "refs/heads/wip"}, {"ref": ""}):
            self.assertEqual(self.run_check(**kw)[0], 1)
        self.client.assert_not_called()
