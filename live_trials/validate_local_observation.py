"""Check a private real-model rehearsal receipt without granting discharge."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import sys
from pathlib import Path
from typing import Any

import jsonschema

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from live_trials.local_recovery_pilot import BASELINE, CONTROL, FAULT, HOLDOUT, REPAIR, digest

ROOT = Path(__file__).resolve().parents[1]
MAX_RECEIPT_BYTES = 16_384


def verify_observation(raw: bytes, trusted_sha256: str) -> dict[str, Any]:
    """The trusted digest must come from the observer, not the case artifact."""
    if len(raw) > MAX_RECEIPT_BYTES:
        raise ValueError("Receipt exceeds size limit.")
    actual = hashlib.sha256(raw).hexdigest()
    if not re.fullmatch(r"[a-f0-9]{64}", trusted_sha256) or not hmac.compare_digest(
        actual, trusted_sha256
    ):
        raise ValueError("Receipt does not match the independently retained digest.")
    receipt = json.loads(raw)
    if not isinstance(receipt, dict):
        raise TypeError("Expected a receipt object.")
    facts = {
        "mode": "local_engineering_rehearsal",
        "qualification": "not_granted",
        "patient": "disposable-label-agent",
        "model": "vex-qwen-fixture",
        "baseline_instruction_sha256": digest(FAULT),
        "candidate_instruction_sha256": digest(REPAIR),
    }
    if any(receipt.get(key) != value for key, value in facts.items()):
        raise ValueError("Receipt does not identify this exact rehearsal.")
    for phase, tokens, prefix in (
        ("baseline", BASELINE, "OLD"),
        ("self_test", BASELINE, "READY"),
        ("heldout_check", HOLDOUT, "READY"),
    ):
        expected = {token: f"{prefix}:{token}" for token in tokens}
        expected.update({token: f"CONTROL:{token}" for token in CONTROL})
        if receipt.get(phase) != expected:
            raise ValueError(f"{phase} lacks the exact expected observations.")
    if receipt.get("rollback_verified") is not True:
        raise ValueError("Rehearsal rollback was not verified.")

    # This is an observation checked by the harness. It is not evidence that
    # a separately identified verifier, operator, or discharge reviewer acted.
    evidence = {
        "evidence_id": f"EV-LOCAL-OBS-{actual[:16].upper()}",
        "kind": "runtime_observation",
        "producer_role": "ci_harness",
        "producer_identity_ref": "ID-LOCAL-OBS-HARNESS",
        "subject": "disposable-label-agent",
        "result": "observed",
        "synthetic": True,
        "visibility": "local_private",
        "scope": "Real local inference; synthetic inputs; no admission or qualification.",
        "artifact_ref": f"receipt:{actual}",
        "integrity": {
            "algorithm": "sha256",
            "digest": f"sha256:{actual}",
            "scope": "external_artifact",
        },
    }
    schema = json.loads((ROOT / "evidence" / "evidence-record.schema.json").read_text())
    jsonschema.validate(evidence, schema)
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--observer-sha256", required=True)
    args = parser.parse_args()
    try:
        with args.receipt.open("rb") as stream:
            raw = stream.read(MAX_RECEIPT_BYTES + 1)
        evidence = verify_observation(raw, args.observer_sha256)
    except (OSError, TypeError, ValueError, jsonschema.ValidationError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(evidence, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
