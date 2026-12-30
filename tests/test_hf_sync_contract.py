import importlib.util
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


WORKFLOW = Path(".github/workflows/hf-sync.yml")
PUBLISHER = Path("scripts/sync_hf_creator_profile.py")
README = Path("README.md")


class HfSyncContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")
        cls.publisher = PUBLISHER.read_text(encoding="utf-8")
        cls.release = cls.workflow + "\n" + cls.publisher
        cls.readme = README.read_text(encoding="utf-8")

    def test_hf_auth_failure_has_stable_fail_closed_diagnostic(self) -> None:
        self.assertIn("def _is_hf_auth_error", self.publisher)
        self.assertIn("except Exception as error:", self.publisher)
        self.assertIn("identity = api.whoami(token=hf_token)", self.publisher)
        self.assertIn(
            'raise RuntimeError("HF_PUBLISH_AUTH_UNAVAILABLE")',
            self.publisher,
        )

    @staticmethod
    def _release_inputs(publisher):
        env = {
            "HF_TOKEN": "synthetic-not-a-token",
            "GITHUB_TOKEN": "synthetic-not-a-token",
            "GITHUB_SHA": "a" * 40,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_REPOSITORY": publisher.EXPECTED_REPOSITORY,
            "GITHUB_RUN_ID": "1",
        }
        snapshot = {
            "source_repository": "szl-holdings/second-brain",
            "source_revision": "b" * 40,
            "corpus_sha256": "d" * 64,
            "frontier_state_sha256": "e" * 64,
            "frontier_candidates_sha256": "f" * 64,
            "frontier_candidate_set_sha256": "c" * 64,
            "public_chunk_count": publisher.EXPECTED_PUBLIC_CHUNKS,
            "frontier_candidate_count": publisher.MIN_FRONTIER_CANDIDATES,
            "frontier_source_count": publisher.MIN_FRONTIER_SOURCES,
            "formula_counts": {
                "attributed": publisher.EXPECTED_ATTRIBUTED_FORMULAS,
                "executable": publisher.EXPECTED_EXECUTABLE_FORMULAS,
                "locked_proven": publisher.EXPECTED_LOCKED_PROVEN,
            },
            "quant_domain_count": publisher.EXPECTED_QUANT_DOMAINS,
            "private_graph_nodes_materialized": 0,
            "raw_graph_nodes_admitted_to_gradients": 0,
            "training_authority": "NONE",
            "promotion_authority": "NONE",
            "execution_authority": "NONE",
            "merge_authority": "NONE",
            "lambda_state": "CONJECTURE_1",
            "pipeline_dependency": {"source_repository": "szl-holdings/a11oy"},
        }
        return env, snapshot

    def test_manifest_reuse_rechecks_destination_before_accepting_head(self) -> None:
        publisher = self._load_publisher()
        env, snapshot = self._release_inputs(publisher)
        api = Mock()
        api.whoami.return_value = {"name": publisher.EXPECTED_IDENTITY}
        api.repo_info.side_effect = [
            SimpleNamespace(id=publisher.SPACE_ID, private=False, sha="d" * 40),
            SimpleNamespace(id="other/space", private=False, sha="d" * 40),
        ]
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(publisher, "current_protected_main", return_value=env["GITHUB_SHA"]),
            patch.object(publisher, "Path") as path,
            patch.object(publisher, "HfApi", return_value=api),
            patch.object(publisher, "live_deploy_manifest", return_value={"workflow_run_id": "1"}),
            patch.object(publisher, "deployment_inputs_match", return_value=True) as match,
            patch.object(publisher, "reusable_hf_head") as check_head,
        ):
            path.return_value.read_text.return_value = json.dumps(snapshot)
            with self.assertRaisesRegex(RuntimeError, "HF_PUBLISH_DESTINATION_MISMATCH"):
                publisher.main()
        match.assert_called_once()
        self.assertEqual(api.repo_info.call_count, 2)
        check_head.assert_not_called()
        api.create_commit.assert_not_called()
        api.update_repo_settings.assert_not_called()

    def test_auth_preflight_aborts_before_destination_or_write(self) -> None:
        publisher = self._load_publisher()
        env, snapshot = self._release_inputs(publisher)
        for status, nested in ((401, False), (403, True), (429, True), (500, False), (None, False)):
            with self.subTest(status=status, nested=nested):
                failure = RuntimeError("synthetic upstream failure")
                if nested:
                    failure.response = SimpleNamespace(status_code=status)
                elif status is not None:
                    failure.status_code = status
                api = Mock(spec=["whoami", "create_commit"])
                api.whoami.side_effect = failure
                with (
                    patch.dict(os.environ, env, clear=True),
                    patch.object(publisher, "current_protected_main", return_value=env["GITHUB_SHA"]),
                    patch.object(publisher, "Path") as path,
                    patch.object(publisher, "HfApi", return_value=api) as client,
                    patch.object(publisher, "ensure_destination") as destination,
                ):
                    path.return_value.read_text.return_value = json.dumps(snapshot)
                    with self.assertRaises(RuntimeError) as caught:
                        publisher.main()
                    client.assert_called_once_with(token=env["HF_TOKEN"])
                    api.whoami.assert_called_once_with(token=env["HF_TOKEN"])
                    destination.assert_not_called()
                    api.create_commit.assert_not_called()
                    if status in (401, 403):
                        self.assertEqual(str(caught.exception), "HF_PUBLISH_AUTH_UNAVAILABLE")
                        self.assertTrue(caught.exception.__suppress_context__)
                    else:
                        self.assertIs(caught.exception, failure)

    @staticmethod
    def _load_publisher() -> ModuleType:
        """Import the real publisher with dependency doubles: no network, no writes."""
        hub = ModuleType("huggingface_hub")
        hub.HfApi = Mock()
        hub.CommitOperationAdd = Mock()
        atlas = ModuleType("ancient_math_atlas")
        atlas.catalog_payload = Mock()
        spec = importlib.util.spec_from_file_location("_hf_sync_destination", PUBLISHER)
        publisher = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {
            "huggingface_hub": hub, "ancient_math_atlas": atlas,
        }), patch.object(sys, "path", list(sys.path)):
            spec.loader.exec_module(publisher)
        return publisher

    def test_unreadable_destination_never_creates_or_changes_settings(self) -> None:
        # The Hub reports 401 as "repository not found", and answers 404 when a
        # valid token cannot see a repository. Neither proves the Space is absent.
        publisher = self._load_publisher()
        for status, expected in (
            (401, "HF_PUBLISH_AUTH_UNAVAILABLE"),
            (403, "HF_PUBLISH_AUTH_UNAVAILABLE"),
            (404, "HF_PUBLISH_DESTINATION_NOT_VISIBLE"),
            (429, None),
            (500, None),
            (None, None),
        ):
            with self.subTest(status=status):
                failure = RuntimeError("synthetic upstream failure")
                if status is not None:
                    failure.response = SimpleNamespace(status_code=status)
                api = Mock()
                api.repo_info.side_effect = failure
                with self.assertRaises(RuntimeError) as caught:
                    publisher.ensure_destination(api)
                if expected is None:
                    self.assertIs(caught.exception, failure)
                else:
                    self.assertEqual(str(caught.exception), expected)
                    self.assertTrue(caught.exception.__suppress_context__)
                api.create_repo.assert_not_called()
                api.update_repo_settings.assert_not_called()

    def test_public_destination_needs_no_settings_write(self) -> None:
        publisher = self._load_publisher()
        api = Mock()
        api.repo_info.return_value = SimpleNamespace(id=publisher.SPACE_ID, private=False)
        publisher.ensure_destination(api)
        api.repo_info.assert_called_once_with(
            repo_id="SZLHOLDINGS/anatomy", repo_type="space"
        )
        api.create_repo.assert_not_called()
        api.update_repo_settings.assert_not_called()

    def test_private_unknown_or_misdirected_destination_stops_every_read(self) -> None:
        publisher = self._load_publisher()
        space = publisher.SPACE_ID
        for fields in (
            None, {}, {"private": False}, {"id": "other/space", "private": False},
            {"id": space}, {"id": space, "private": None},
            {"id": space, "private": True}, {"id": space, "private": "false"},
            {"id": space, "private": 0},
        ):
            with self.subTest(fields=fields):
                api = Mock()
                api.repo_info.return_value = None if fields is None else SimpleNamespace(**fields)
                expected = ("HF_PUBLISH_DESTINATION_NOT_PUBLIC"
                            if fields and fields.get("id") == space
                            else "HF_PUBLISH_DESTINATION_MISMATCH")
                with self.assertRaisesRegex(RuntimeError, expected):
                    publisher.ensure_destination(api)
                with self.assertRaisesRegex(RuntimeError, expected):
                    publisher.wait_running(api, "a" * 40, timeout_seconds=1)
                self.assertEqual(api.repo_info.call_count, 2)
                api.get_space_runtime.assert_not_called()
                api.restart_space.assert_not_called()
                api.create_repo.assert_not_called()
                api.update_repo_settings.assert_not_called()

    def test_visibility_change_while_waiting_stops_before_restart(self) -> None:
        publisher = self._load_publisher()
        api = Mock()
        api.repo_info.side_effect = [
            SimpleNamespace(id=publisher.SPACE_ID, private=private, sha="a" * 40)
            for private in (False, True)
        ]
        api.get_space_runtime.return_value = SimpleNamespace(stage="BUILDING")
        with patch.object(publisher.time, "sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "HF_PUBLISH_DESTINATION_NOT_PUBLIC"):
                publisher.wait_running(api, "a" * 40)
        sleep.assert_called_once_with(10)
        api.get_space_runtime.assert_called_once_with(repo_id=publisher.SPACE_ID)
        api.restart_space.assert_not_called()
        api.update_repo_settings.assert_not_called()

    def test_public_running_revision_is_accepted(self) -> None:
        publisher = self._load_publisher()
        api = Mock()
        api.repo_info.return_value = SimpleNamespace(
            id=publisher.SPACE_ID, private=False, sha="b" * 40
        )
        api.get_space_runtime.return_value = SimpleNamespace(stage="RUNNING")
        with patch.object(publisher.time, "sleep", side_effect=AssertionError("unexpected retry")):
            publisher.wait_running(api, "b" * 40)
        api.repo_info.assert_called_once_with(repo_id=publisher.SPACE_ID, repo_type="space")
        api.update_repo_settings.assert_not_called()
        api.restart_space.assert_not_called()

    def test_runtime_files_are_in_upload_contract(self) -> None:
        for path in (
            "README.md",
            "Dockerfile",
            ".dockerignore",
            "server.py",
            "organ_integrity.py",
            "living_runtime.py",
            "second_brain_runtime.py",
            "neural-quant-v7.js",
            "neural-quant-v7.css",
            ".runtime/second-brain/manifest.json",
            ".runtime/second-brain/brain-corpus.public.jsonl",
            ".runtime/second-brain/frontier-state.v1.json",
            ".runtime/second-brain/frontier-candidates.public.jsonl",
            ".runtime/second-brain/source.json",
        ):
            self.assertIn(f'"{path}"', self.publisher, path)
        self.assertIn('"*.html"', self.publisher)
        self.assertIn('"*.js"', self.publisher)
        self.assertIn('"*.css"', self.publisher)
        self.assertNotIn('"index.html", "live-body.html"', self.publisher)

    def test_every_main_push_schedules_a_replacement_deploy(self) -> None:
        push_trigger = self.workflow.split("workflow_dispatch:", 1)[0]
        self.assertNotIn("paths:", push_trigger)
        self.assertIn("group: anatomy-hf-creator-sync", self.workflow)
        self.assertIn("cancel-in-progress: false", self.workflow)
        self.assertIn("python scripts/materialize_second_brain.py", self.workflow)
        self.assertIn("python scripts/sync_hf_creator_profile.py", self.workflow)

    def test_organization_destination_is_the_only_public_destination(self) -> None:
        self.assertIn('SPACE_ID = "SZLHOLDINGS/anatomy"', self.publisher)
        self.assertIn('EXPECTED_IDENTITY = "SZLHOLDINGS"', self.publisher)
        self.assertIn(
            'LIVE_BASE = "https://szlholdings-anatomy.hf.space"',
            self.publisher,
        )
        self.assertIn(
            "Publish and verify SZLHOLDINGS/anatomy",
            self.workflow,
        )
        self.assertNotIn('SPACE_ID = "betterwithage/anatomy"', self.publisher)
        self.assertNotIn('betterwithage-anatomy.hf.space', self.publisher)

    def test_release_tooling_is_exactly_pinned(self) -> None:
        self.assertIn("huggingface_hub==1.23.0", self.workflow)
        self.assertNotIn("huggingface_hub>=", self.workflow)

    def test_release_waits_for_exact_live_revision(self) -> None:
        self.assertIn('current_sha == target_sha and stage == "RUNNING"', self.publisher)
        self.assertIn('"BUILD_ERROR"', self.publisher)
        self.assertIn('/version?refresh=1', self.publisher)
        self.assertIn('/.well-known/szl-source.json?refresh=1', self.publisher)
        self.assertIn('source["deployment"]["hf_revision"] == target_sha', self.publisher)
        self.assertIn('source["source"]["commit"] == source_revision', self.publisher)
        self.assertIn(
            'source["deployment"]["workflow_run_id"] == workflow_run_id',
            self.publisher,
        )

    def test_release_generates_exact_source_manifest(self) -> None:
        self.assertIn('"schema": "szl.hf-deploy-manifest/v1"', self.publisher)
        self.assertIn('EXPECTED_REPOSITORY = "szl-holdings/anatomy"', self.publisher)
        self.assertIn('"source_revision": source_revision', self.publisher)
        self.assertIn('"workflow_run_id": workflow_run_id', self.publisher)
        self.assertIn('path_in_repo="hf-deploy-manifest.json"', self.publisher)
        self.assertIn(
            'f"hf-sync: source {source_revision} "',
            self.publisher,
        )
        self.assertNotIn("os.environ.get('GITHUB_SHA','')[:8]", self.release)

    def test_release_binds_manifest_to_hf_commit_metadata(self) -> None:
        self.assertIn('workflow_run_id = os.environ.get("GITHUB_RUN_ID", "")', self.publisher)
        self.assertIn('if not workflow_run_id.isdigit():', self.publisher)
        self.assertIn(
            'f"hf-sync: source {source_revision} "',
            self.publisher,
        )
        self.assertIn('f"run {workflow_run_id}"', self.publisher)

    def test_release_rechecks_exact_current_main_at_mutation_boundary(self) -> None:
        for contract in (
            "GITHUB_TOKEN: ${{ github.token }}",
            'source_ref != "refs/heads/main"',
            'repository != EXPECTED_REPOSITORY',
            'f"/repos/{repository}/commits/main"',
            "current_protected_main(repository, github_token) != source_revision",
        ):
            self.assertIn(contract, self.release)
        self.assertLess(
            self.publisher.index(
                "current_protected_main(repository, github_token) != source_revision"
            ),
            self.publisher.index("api.create_commit("),
        )

    def test_release_verifies_public_health_and_brain_boundary(self) -> None:
        for contract in (
            'LIVE_BASE + "/healthz"',
            'health["transport_state"] == "REACHABLE"',
            'living["experience"] == "NEURAL_QUANT_V7"',
            'living["organs"]["brain"]["chunk_count"] == EXPECTED_PUBLIC_CHUNKS',
            'brain["private_graph_nodes_loaded"] == 0',
            'brain["raw_graph_nodes_admitted_to_gradients"] == 0',
            'brain["content_access"] == "HANDLES_ONLY"',
            'brain["training_authority"] == "NONE"',
            'brain["promotion_authority"] == "NONE"',
            'brain["execution_authority"] == "NONE"',
            'brain["merge_authority"] == "NONE"',
            'assert_handles_only(search)',
        ):
            self.assertIn(contract, self.publisher)

    def test_release_verifies_frontier_formula_quant_and_ouroboros(self) -> None:
        for route in (
            "/api/anatomy/v1/brain/frontier",
            "/api/anatomy/v1/brain/formulas",
            "/api/anatomy/v1/brain/quant",
            "/api/anatomy/v1/brain/ouroboros",
            "/api/anatomy/v1/brain/neural-quant-v7",
        ):
            self.assertIn(route, self.publisher)
        for contract in (
            'frontier["state"] == "REVIEW_REQUIRED"',
            'frontier["candidate_set_sha256"] == candidate_set_sha256',
            'formulas["attributed_formula_count"] == EXPECTED_ATTRIBUTED_FORMULAS',
            'formulas["executable_formula_count"] == EXPECTED_EXECUTABLE_FORMULAS',
            'formulas["locked_proven_count"] == EXPECTED_LOCKED_PROVEN',
            'formulas["f_number_mapping"] == "UNKNOWN_NOT_INFERRED"',
            'formulas["lambda_status"] == "CONJECTURE_1_OPEN_ADVISORY_ONLY"',
            'quant["quant_domain_count"] == EXPECTED_QUANT_DOMAINS',
            'ouroboros["loop_contract"]["bounded"] is None',
            'ouroboros["loop_contract"]["terminating"] is None',
            'ouroboros["loop_contract"]["receipt_closed"] is None',
            'ouroboros["loop_contract"]["recommendations_executed"] is False',
            'neural["version"] == "7.0.0"',
        ):
            self.assertIn(contract, self.publisher)

    def test_release_blocks_raw_runtime_files(self) -> None:
        self.assertIn(
            'LIVE_BASE + "/.runtime/second-brain/frontier-candidates.public.jsonl"',
            self.publisher,
        )
        self.assertIn(
            ') == 404',
            self.publisher,
        )

    def test_release_verifies_public_version_and_evidence(self) -> None:
        for contract in (
            'LIVE_BASE + "/version?refresh=1"',
            'LIVE_BASE + "/evidence?refresh=1"',
            'version["gitSha"] == source_revision',
            'version["deploymentRevision"] == target_sha',
            'version["secondBrainSourceRevision"] == brain_revision',
            'version["secondBrainCandidateSetSha256"] == candidate_set_sha256',
            'version["experienceVersion"] == "NEURAL_QUANT_V7"',
            'evidence["gitSha"] == source_revision',
            'evidence["source"]["deployment"]["hf_revision"] == target_sha',
            'evidence["dependencies"]["secondBrain"]["candidateSetSha256"]',
        ):
            self.assertIn(contract, self.publisher)

    def test_release_is_bounded_to_public_read_only_second_brain(self) -> None:
        for contract in (
            '"authority_state": "READ_ONLY"',
            '"content_access": "HANDLES_ONLY"',
            '"candidate_state": "DISCOVERED_REVIEW_REQUIRED"',
            '"private_graph_nodes_materialized": 0',
            '"raw_graph_nodes_admitted_to_gradients": 0',
            '"training_authority": "NONE"',
            '"promotion_authority": "NONE"',
            '"execution_authority": "NONE"',
            '"merge_authority": "NONE"',
            '"lambda_state": "CONJECTURE_1"',
            'for key, value in expected_zero_authority.items():',
            'brain_source.get(key)',
            'brain_source.get("public_chunk_count")',
            'brain_source.get("frontier_candidate_count")',
            'brain_source.get("frontier_source_count")',
            'brain_source.get("quant_domain_count")',
        ):
            self.assertIn(contract, self.publisher)

    def test_stale_space_only_docker_claim_is_absent(self) -> None:
        self.assertNotIn("does not exist in this repo", self.release)
        self.assertNotIn("Space-only Dockerfile", self.release)

    def test_archived_uds_source_is_not_advertised(self) -> None:
        self.assertNotIn(
            "https://github.com/szl-holdings/szl-uds-deployment",
            self.readme,
        )
        for active_source in ("a11oy", "killinchu", "szl-mesh"):
            self.assertIn(
                f"https://github.com/szl-holdings/{active_source}",
                self.readme,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
