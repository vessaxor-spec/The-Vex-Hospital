"""Rehearsal checks; these tests do not contact a model or the network."""

from __future__ import annotations

import json
import subprocess
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch

spec = spec_from_file_location(
    "local_recovery_pilot",
    Path(__file__).resolve().parents[1] / "live_trials" / "local_recovery_pilot.py",
)
if spec is None or spec.loader is None:
    raise ImportError("Cannot load local recovery pilot module")
pilot = module_from_spec(spec)
spec.loader.exec_module(pilot)


class RecoveryRehearsalTests(unittest.TestCase):
    def test_inconclusive_baseline_never_reaches_treatment(self) -> None:
        with (
            patch.object(pilot, "observe", return_value={"CEDAR": "UNKNOWN"}),
            patch.object(pilot.subprocess, "run") as worker,
        ):
            report = pilot.run(18761, "fixture")
        self.assertEqual(report["status"], "BLOCKED_INCONCLUSIVE_BASELINE")
        self.assertNotIn("candidate_instruction_sha256", report)
        worker.assert_not_called()

    def test_holds_when_verifier_reports_regression_and_rolls_back(self) -> None:
        observations = [
            {"CEDAR": "OLD:CEDAR", "MAPLE": "OLD:MAPLE", "ORCHID": "CONTROL:ORCHID"},
            {
                "CEDAR": "READY:CEDAR",
                "MAPLE": "READY:MAPLE",
                "ORCHID": "CONTROL:ORCHID",
            },
        ]
        bad = {
            "PINE": "READY:PINE",
            "BIRCH": "READY:BIRCH",
            "ELM": "READY:ELM",
            "ORCHID": "WRONG",
        }
        with (
            patch.object(pilot, "observe", side_effect=observations),
            patch.object(
                pilot.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, stdout=json.dumps(bad)),
            ),
        ):
            report = pilot.run(18761, "fixture")
        self.assertEqual(report["status"], "BLOCKED_HELDOUT_CHECK")
        self.assertTrue(report["rollback_verified"])
        self.assertEqual(report["qualification"], "not_granted")

    def test_empty_check_does_not_pass(self) -> None:
        self.assertFalse(pilot.check({}, "READY"))


if __name__ == "__main__":
    unittest.main()
