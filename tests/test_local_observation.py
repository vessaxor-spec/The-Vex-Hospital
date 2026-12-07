from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest

from live_trials.local_recovery_pilot import FAULT, REPAIR, digest
from live_trials.validate_local_observation import verify_observation


def fixture() -> dict[str, Any]:
    return {
        "mode": "local_engineering_rehearsal",
        "qualification": "not_granted",
        "patient": "disposable-label-agent",
        "model": "vex-qwen-fixture",
        "baseline_instruction_sha256": digest(FAULT),
        "candidate_instruction_sha256": digest(REPAIR),
        "baseline": {"CEDAR": "OLD:CEDAR", "MAPLE": "OLD:MAPLE", "ORCHID": "CONTROL:ORCHID"},
        "self_test": {"CEDAR": "READY:CEDAR", "MAPLE": "READY:MAPLE", "ORCHID": "CONTROL:ORCHID"},
        "heldout_check": {
            "PINE": "READY:PINE",
            "BIRCH": "READY:BIRCH",
            "ELM": "READY:ELM",
            "ORCHID": "CONTROL:ORCHID",
        },
        "rollback_verified": True,
    }


def pack(data: dict[str, Any]) -> tuple[bytes, str]:
    raw = json.dumps(data).encode()
    return raw, hashlib.sha256(raw).hexdigest()


def test_only_emits_runtime_observation() -> None:
    evidence = verify_observation(*pack(fixture()))
    assert evidence["kind"] == "runtime_observation"
    assert evidence["result"] == "observed"
    assert evidence["visibility"] == "local_private"


@pytest.mark.parametrize(
    ("key", "changed"),
    [
        ("heldout_check", {"PINE": "READY:PINE"}),
        ("baseline", {"CEDAR": "OLD:CEDAR", "MAPLE": "READY:MAPLE", "ORCHID": "CONTROL:ORCHID"}),
        ("self_test", {"CEDAR": "READY:CEDAR", "MAPLE": "READY:MAPLE", "ORCHID": "READY:ORCHID"}),
        ("candidate_instruction_sha256", "0" * 64),
        ("rollback_verified", False),
        ("qualification", "granted"),
    ],
)
def test_refuses_bad_evidence_even_with_matching_hash(key: str, changed: object) -> None:
    with pytest.raises(ValueError, match="(?i)rehearsal|observations"):
        verify_observation(*pack({**fixture(), key: changed, "status": "PASS"}))


def test_refuses_modified_bytes() -> None:
    raw, pin = pack(fixture())
    with pytest.raises(ValueError, match="digest"):
        verify_observation(raw + b"\n", pin)
