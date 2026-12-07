from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.run_live_trial import (  # noqa: E402
    TrialFailure,
    enforce_adapter_policy,
    execute_trial,
    filtered_environment,
    live_approval_pin,
    load_json,
    validate_manifest,
)

MANIFEST = ROOT / "live_trials" / "manifests" / "TRIAL-EVAL-001-MOCK.json"


class LiveTrialHarnessTests(unittest.TestCase):
    def base_manifest(self) -> dict[str, Any]:
        return load_json(MANIFEST)

    def test_mock_trial_passes_existing_hospital_evaluator(self):
        result = execute_trial(self.base_manifest())
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["case_id"], "EVAL-001")
        self.assertEqual(result["playbook"], "GENERIC")
        self.assertEqual(result["usage"]["cost_usd"], 0)

    def test_unknown_adapter_fails(self):
        manifest = self.base_manifest()
        manifest["adapter_id"] = "UNKNOWN"

        with self.assertRaises(TrialFailure):
            execute_trial(manifest)

    def test_network_policy_escalation_fails(self):
        manifest = self.base_manifest()
        manifest["network_access"] = True

        with self.assertRaisesRegex(TrialFailure, "network policy"):
            execute_trial(manifest)

    def test_overbudget_adapter_fails(self):
        manifest = self.base_manifest()
        manifest["adapter_id"] = "MOCK_OVERBUDGET"
        manifest["budgets"]["max_cost_usd"] = 1
        manifest["budgets"]["max_requests"] = 5
        manifest["budgets"]["max_tool_actions"] = 5

        with self.assertRaisesRegex(TrialFailure, "max_cost_usd"):
            execute_trial(manifest)

    def test_timeout_adapter_fails(self):
        manifest = self.base_manifest()
        manifest["adapter_id"] = "MOCK_TIMEOUT"
        manifest["budgets"]["timeout_seconds"] = 1

        with self.assertRaisesRegex(TrialFailure, "timeout_seconds"):
            execute_trial(manifest)

    def test_adapter_case_mismatch_fails(self):
        manifest = self.base_manifest()
        manifest["adapter_id"] = "MOCK_MISMATCH"

        with self.assertRaisesRegex(TrialFailure, "case_id does not match"):
            execute_trial(manifest)

    def test_live_mode_requires_per_run_authorization(self):
        manifest = self.base_manifest()
        manifest["execution_mode"] = "live"
        manifest["network_access"] = True

        adapter = {
            "supports_live": True,
            "requires_network": True,
            "test_only": False,
            "playbooks": ["GENERIC"],
            "credential_env": [],
        }

        with self.assertRaisesRegex(TrialFailure, "per-run operator authorization"):
            enforce_adapter_policy(manifest, adapter, authorize_live=None)

        with self.assertRaisesRegex(TrialFailure, "per-run operator authorization"):
            enforce_adapter_policy(manifest, adapter, authorize_live="AUTH-SYNTHETIC-TEST")

        manifest["treatment_scope"] = {
            "client_id": "test-client",
            "baseline_sha256": "a" * 64,
            "candidate_sha256": "b" * 64,
            "treatment": "Replace stale label-prefix instruction.",
            "rollback": "Restore baseline instruction in disposable workspace.",
            "verification_plan_sha256": "c" * 64,
        }
        validate_manifest(manifest)
        pin = live_approval_pin(manifest)
        enforce_adapter_policy(manifest, adapter, authorize_live=pin)
        self.assertEqual(pin, live_approval_pin(dict(reversed(list(manifest.items())))))
        for key, changed in (
            ("client_id", "another-client"),
            ("candidate_sha256", "d" * 64),
            ("rollback", "Discard workspace."),
            ("verification_plan_sha256", "e" * 64),
        ):
            with self.subTest(key=key):
                altered = {
                    **manifest,
                    "treatment_scope": {**manifest["treatment_scope"], key: changed},
                }
                with self.assertRaisesRegex(TrialFailure, "exact manifest"):
                    enforce_adapter_policy(altered, adapter, authorize_live=pin)
        manifest["budgets"]["max_requests"] += 1
        with self.assertRaisesRegex(TrialFailure, "exact manifest"):
            enforce_adapter_policy(manifest, adapter, authorize_live=pin)

    def test_live_manifest_without_treatment_scope_fails(self):
        manifest = self.base_manifest()
        manifest["execution_mode"] = "live"
        with self.assertRaisesRegex(jsonschema.ValidationError, "treatment_scope"):
            validate_manifest(manifest)

    def test_test_only_adapter_cannot_run_live(self):
        manifest = self.base_manifest()
        manifest["execution_mode"] = "live"

        adapter = {
            "supports_live": True,
            "requires_network": False,
            "test_only": True,
            "playbooks": ["GENERIC"],
            "credential_env": [],
        }

        with self.assertRaisesRegex(TrialFailure, "Test-only adapter"):
            enforce_adapter_policy(
                manifest,
                adapter,
                authorize_live="AUTH-SYNTHETIC-TEST",
            )

    def test_filtered_environment_passes_only_declared_credentials(self):
        adapter = {
            "credential_env": ["VEX_ALLOWED_SECRET"],
        }

        with patch.dict(
            os.environ,
            {
                "VEX_ALLOWED_SECRET": "allowed-value",
                "VEX_UNRELATED_SECRET": "must-not-pass",
            },
            clear=True,
        ):
            env = filtered_environment(adapter, "live")

        self.assertEqual(env["VEX_ALLOWED_SECRET"], "allowed-value")
        self.assertNotIn("VEX_UNRELATED_SECRET", env)

    def test_adapter_cannot_inherit_interpreter_configuration(self):
        for name in ("PATH", "PYTHONPATH", "LD_PRELOAD"):
            with self.subTest(name=name), self.assertRaisesRegex(TrialFailure, "VEX_ namespace"):
                filtered_environment({"credential_env": [name]}, "mock")

    def test_missing_declared_live_credential_fails(self):
        adapter = {
            "credential_env": ["VEX_REQUIRED_SECRET"],
        }

        with (
            patch.dict(os.environ, {}, clear=True),
            self.assertRaisesRegex(TrialFailure, "Missing live adapter credential"),
        ):
            filtered_environment(adapter, "live")


if __name__ == "__main__":
    unittest.main()
