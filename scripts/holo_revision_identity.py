# SPDX-License-Identifier: Apache-2.0
"""Strict, offline-only identities for the Holographic v7 live witness.

A revision-shaped string is not proof of deployment, signer identity, or
correct source bytes. These predicates only reject syntactically invalid
values before any release witness can label an observation LIVE.
"""
from __future__ import annotations

import re
import hashlib
import json

_SHA40 = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def is_sha40(value: object) -> bool:
    """Allow only the canonical lower-case 40-digit hexadecimal Git revision."""
    return type(value) is str and _SHA40.fullmatch(value) is not None and value != "0" * 40


def is_sha256(value: object) -> bool:
    """Allow only a canonical lower-case 64-digit SHA-256 digest."""
    return type(value) is str and _SHA256.fullmatch(value) is not None and value != "0" * 64


SOURCE_REPOSITORY = "szl-holdings/anatomy"
_ATLAS_COUNTS = {
    "attributed_formula_count": 30,
    "executable_formula_count": 21,
    "quant_domain_count": 9,
    "locked_proven_formula_count": 8,
}
_ATLAS_MAPPING = "UNKNOWN_NOT_INFERRED"
_REASON_CODES = {
    "deployment has not converged": "DEPLOYMENT_NOT_CONVERGED",
    "all routes answered but the exact source or v7 contract did not match": "SOURCE_OR_CONTRACT_MISMATCH",
    "one or more creator-profile routes are not reachable": "ROUTE_UNREACHABLE",
}


def require_run_revision(run_sha: object, checkout_sha: object) -> str:
    """The tested checkout and the live witness must share one immutable SHA."""
    if not is_sha40(run_sha) or not is_sha40(checkout_sha) or run_sha != checkout_sha:
        raise ValueError("RUN_SOURCE_IDENTITY_MISMATCH")
    return run_sha


def _object(value):
    return value if isinstance(value, dict) else {}


def _count(value):
    return value if type(value) is int and 0 <= value <= 1_000_000 else None


def _known(value, expected):
    return expected if type(value) is str and value == expected else None


def build_live_witness_receipt(*, expected, passed, reason, source, status, v7):
    """Allowlist observed scalar metadata; never publish arbitrary remote fields.

    `passed` comes from the separate complete, exact-source validation. This
    builder additionally refuses an inconsistent success identity. On failures
    authority is NOT_OBSERVED rather than inferred from route availability.
    No runtime calls or clinical/model effects.
    """
    if not is_sha40(expected):
        raise ValueError("RUN_SOURCE_IDENTITY_MISMATCH")
    source, status, v7 = map(_object, (source, status, v7))
    source_fields = _object(source.get("source"))
    deployment = _object(source.get("deployment"))
    remote_atlas = _object(status.get("formula_atlas"))
    atlas = {key: _count(remote_atlas.get(key)) for key in _ATLAS_COUNTS}
    atlas["f_number_to_executable_mapping"] = _known(
        remote_atlas.get("f_number_to_executable_mapping"), _ATLAS_MAPPING
    )
    observed = source_fields.get("commit")
    hf_revision = deployment.get("hf_revision")
    brain_revision = status.get("second_brain_source_revision")
    candidate_digest = status.get("candidate_set_sha256")
    alignment = _known(source.get("alignment_state"), "SOURCE_BOUND_DEPLOYMENT")
    v7_state = _known(v7.get("state"), "SOURCE_BOUND_READ_ONLY")
    live = (
        passed is True
        and source_fields.get("repository") == SOURCE_REPOSITORY
        and observed == expected and is_sha40(observed) and is_sha40(hf_revision)
        and is_sha40(brain_revision) and is_sha256(candidate_digest)
        and alignment is not None and v7_state is not None
        and status.get("state") == "SOURCE_BOUND_REVIEW_MEMORY"
        and all(atlas[k] == value for k, value in _ATLAS_COUNTS.items())
        and atlas["f_number_to_executable_mapping"] == _ATLAS_MAPPING
    )
    failure_reason = None
    if not live:
        failure_reason = "RECEIPT_IDENTITY_UNVERIFIED" if passed is True else (
            _REASON_CODES.get(reason, "UNVERIFIED") if type(reason) is str else "UNVERIFIED"
        )
    receipt = {
        "schema": "szl.anatomy.holographic-v7-live-witness/v1",
        "state": "LIVE" if live else "UNAVAILABLE",
        "source_repository": SOURCE_REPOSITORY,
        "expected_source_revision": expected,
        "observed_source_revision": observed if is_sha40(observed) else None,
        "observed_hf_revision": hf_revision if is_sha40(hf_revision) else None,
        "alignment_state": alignment,
        "second_brain_source_revision": brain_revision if is_sha40(brain_revision) else None,
        "candidate_set_sha256": candidate_digest if is_sha256(candidate_digest) else None,
        "candidate_count": _count(status.get("candidate_count")),
        "formula_atlas": atlas,
        "v7_state": v7_state,
        "failure_reason": failure_reason,
        "authority": {
            "content_access": "HANDLES_ONLY" if live else "NOT_OBSERVED",
            "training": "NONE" if live else "NOT_OBSERVED",
            "promotion": "NONE" if live else "NOT_OBSERVED",
            "execution": "NONE" if live else "NOT_OBSERVED",
            "private_graph": "NOT_PRESENT" if live else "NOT_OBSERVED",
        },
    }
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
    receipt["receipt_sha256"] = hashlib.sha256(canonical).hexdigest()
    return receipt
