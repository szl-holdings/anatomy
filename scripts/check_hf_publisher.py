#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run only the read-only Anatomy publisher checks. No materialization or commits."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sync_hf_creator_profile import EXPECTED_REPOSITORY, checked_publisher


def main() -> int:
    if (os.environ.get("GITHUB_REPOSITORY") != EXPECTED_REPOSITORY
            or os.environ.get("GITHUB_REF") != "refs/heads/main"):
        print("::error::HF_PUBLISH_SOURCE_MISMATCH", file=sys.stderr)
        return 1
    try:
        checked_publisher(os.environ.get("HF_TOKEN", ""))
    except Exception as exc:
        # Never render a provider exception, URL, account, or a credential.
        reasons = {
            "HF_PUBLISH_AUTH_UNAVAILABLE", "HF_PUBLISH_DESTINATION_NOT_VISIBLE",
            "HF_PUBLISH_DESTINATION_MISMATCH", "HF_PUBLISH_DESTINATION_NOT_PUBLIC",
            "HF_PUBLISH_IDENTITY_INVALID", "HF_PUBLISH_IDENTITY_MISMATCH",
            "HF_TOKEN is unavailable",
        }
        reason = "HF_PUBLISH_PREFLIGHT_UNAVAILABLE"
        if type(exc) is RuntimeError and len(exc.args) == 1:
            candidate = exc.args[0]
            if type(candidate) is str and candidate in reasons:
                reason = candidate
        print(f"::error::{reason}", file=sys.stderr)
        return 1
    print("Publisher identity and public destination confirmed. Write access remains untested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
