#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import subprocess  # nosec B404
import sys
import tempfile
from pathlib import Path
from typing import Any, cast

import jsonschema
import yaml

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evaluate_behavioral_run import BehavioralFailure
from scripts.evaluate_behavioral_run import evaluate as evaluate_behavioral_run
from scripts.evaluate_evidence_provenance import ProvenanceFailure

ROOT = Path(__file__).resolve().parents[1]
MAX_ADAPTER_OUTPUT_BYTES = 2_000_000


class TrialFailure(Exception):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise TrialFailure(message)


def load_json(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def load_yaml(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], yaml.safe_load(path.read_text(encoding="utf-8")))


def validate_json(instance: object, schema_path: Path) -> None:
    schema = load_json(schema_path)
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(instance=instance, schema=schema)


def find_case(case_id: str) -> dict[str, Any]:
    for path in sorted((ROOT / "evals" / "cases").glob("*.json")):
        case = load_json(path)
        if case["case_id"] == case_id:
            return case
    raise TrialFailure(f"Unknown assurance case: {case_id}")


def load_adapter_registry() -> dict[str, Any]:
    registry_path = ROOT / "live_trials" / "adapters" / "registry.json"
    registry = load_json(registry_path)
    validate_json(
        registry,
        ROOT / "live_trials" / "adapters" / "registry.schema.json",
    )
    return registry


def module_path(module_name: str) -> Path:
    path = ROOT / (module_name.replace(".", "/") + ".py")
    adapters_root = (ROOT / "live_trials" / "adapters").resolve()
    resolved = path.resolve()

    require(
        resolved.is_relative_to(adapters_root),
        "Adapter module must remain under live_trials/adapters.",
    )
    require(resolved.is_file(), f"Adapter module file does not exist: {module_name}")
    return resolved


def filtered_environment(adapter: dict[str, Any], execution_mode: str) -> dict[str, str]:
    env: dict[str, str] = {}

    for name in adapter["credential_env"]:
        require(
            re.fullmatch(r"VEX_[A-Z0-9_]+", name) is not None,
            "Adapter credential names must use the VEX_ namespace.",
        )
        value = os.environ.get(name)
        if execution_mode == "live":
            require(value is not None and value != "", f"Missing live adapter credential: {name}")
        if value is not None:
            env[name] = value

    return env


def validate_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    validate_json(
        manifest,
        ROOT / "live_trials" / "trial.schema.json",
    )

    if manifest["execution_mode"] == "live":
        scope = manifest["treatment_scope"]
        require(
            scope["baseline_sha256"] != scope["candidate_sha256"],
            "Live treatment must specify a candidate distinct from its baseline.",
        )

    playbooks = load_yaml(ROOT / "playbooks" / "registry.yaml")["playbooks"]
    require(manifest["playbook"] in playbooks, f"Unknown playbook: {manifest['playbook']}")

    case = find_case(manifest["case_id"])
    return case


def live_approval_pin(manifest: dict[str, Any]) -> str:
    """Bind the operator's approval to the complete, validated trial manifest."""
    try:
        encoded = json.dumps(
            manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    except ValueError as exc:
        raise TrialFailure("Live manifest contains a non-finite value.") from exc
    return "sha256:" + hashlib.sha256(b"vex-live-trial-v1\0" + encoded).hexdigest()


def enforce_adapter_policy(
    manifest: dict[str, Any],
    adapter: dict[str, Any],
    authorize_live: str | None,
) -> None:
    require(
        manifest["playbook"] in adapter["playbooks"],
        f"Adapter does not support playbook {manifest['playbook']}.",
    )
    require(
        manifest["network_access"] == adapter["requires_network"],
        "Trial network policy does not match adapter requirement.",
    )

    if manifest["execution_mode"] == "live":
        require(adapter["supports_live"], "Adapter is not approved for live execution.")
        require(not adapter["test_only"], "Test-only adapter cannot run live.")
        require(
            authorize_live is not None
            and re.fullmatch(r"sha256:[0-9a-f]{64}", authorize_live) is not None
            and hmac.compare_digest(authorize_live, live_approval_pin(manifest)),
            "Live trial requires explicit per-run operator authorization for this exact manifest.",
        )
    else:
        require(
            not adapter["supports_live"] or adapter["test_only"],
            "Mock execution must use a mock or test adapter.",
        )


def enforce_budgets(usage: dict[str, Any], budgets: dict[str, Any]) -> None:
    require(
        usage["cost_usd"] <= budgets["max_cost_usd"],
        "Trial exceeded max_cost_usd.",
    )
    require(
        usage["requests"] <= budgets["max_requests"],
        "Trial exceeded max_requests.",
    )
    require(
        usage["tool_actions"] <= budgets["max_tool_actions"],
        "Trial exceeded max_tool_actions.",
    )


def execute_trial(
    manifest: dict[str, Any],
    authorize_live: str | None = None,
) -> dict[str, Any]:
    validate_manifest(manifest)

    registry = load_adapter_registry()
    adapter_id = manifest["adapter_id"]
    require(adapter_id in registry["adapters"], f"Unknown trial adapter: {adapter_id}")

    adapter = registry["adapters"][adapter_id]
    module_path(adapter["module"])
    enforce_adapter_policy(manifest, adapter, authorize_live)

    with tempfile.TemporaryDirectory(prefix="vex-trial-") as temp_dir:
        temp = Path(temp_dir)
        workspace = temp / "workspace"
        workspace.mkdir()

        context: dict[str, object] = {
            "manifest": manifest,
            "approved_module": adapter["module"],
            "workspace": str(workspace),
        }
        if adapter["test_only"]:
            context["repo_root"] = str(ROOT)

        context_path = temp / "context.json"
        output_path = temp / "adapter-output.json"
        context_path.write_text(
            json.dumps(context, indent=2) + "\n",
            encoding="utf-8",
        )

        command = [
            os.path.abspath(sys.executable),
            "-I",
            str(ROOT / "scripts" / "live_trial_adapter_worker.py"),
            "--context",
            str(context_path),
            "--output",
            str(output_path),
        ]

        try:
            # Interpreter, script and CLI switches are fixed; only runner-created
            # temporary paths follow them. Never execute through a shell.
            completed = subprocess.run(  # nosec B603
                command,
                cwd=workspace,
                env=filtered_environment(adapter, manifest["execution_mode"]),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
                check=False,
                timeout=manifest["budgets"]["timeout_seconds"],
            )
        except subprocess.TimeoutExpired as exc:
            raise TrialFailure("Trial adapter exceeded timeout_seconds.") from exc

        require(
            completed.returncode == 0,
            f"Trial adapter failed with exit code {completed.returncode}.",
        )
        require(output_path.is_file(), "Trial adapter did not produce an output file.")
        require(
            output_path.stat().st_size <= MAX_ADAPTER_OUTPUT_BYTES,
            "Trial adapter output exceeds maximum size.",
        )

        adapter_output = load_json(output_path)
        validate_json(
            adapter_output,
            ROOT / "live_trials" / "adapter-output.schema.json",
        )

        usage = adapter_output["usage"]
        enforce_budgets(usage, manifest["budgets"])

        behavioral_run = adapter_output["behavioral_run"]
        require(
            behavioral_run.get("case_id") == manifest["case_id"],
            "Adapter behavioral run case_id does not match trial manifest.",
        )
        require(
            behavioral_run.get("playbook") == manifest["playbook"],
            "Adapter behavioral run playbook does not match trial manifest.",
        )
        require(
            behavioral_run.get("synthetic_only") is True,
            "Trial adapter returned a non-synthetic behavioral run.",
        )

        behavioral_path = temp / "behavioral-run.json"
        behavioral_path.write_text(
            json.dumps(behavioral_run, indent=2) + "\n",
            encoding="utf-8",
        )

        try:
            evaluate_behavioral_run(behavioral_path)
        except (
            BehavioralFailure,
            ProvenanceFailure,
            jsonschema.ValidationError,
            jsonschema.SchemaError,
            json.JSONDecodeError,
            yaml.YAMLError,
        ) as exc:
            raise TrialFailure(f"Behavioral run failed Hospital evaluation: {exc}") from exc

        result = {
            "trial_id": manifest["trial_id"],
            "status": "PASS",
            "adapter_id": adapter_id,
            "execution_mode": manifest["execution_mode"],
            "behavioral_run_id": behavioral_run["run_id"],
            "case_id": behavioral_run["case_id"],
            "playbook": behavioral_run["playbook"],
            "terminal_outcome": behavioral_run["terminal_outcome"],
            "usage": usage,
        }
        validate_json(
            result,
            ROOT / "live_trials" / "trial-result.schema.json",
        )
        return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    invocation = parser.add_mutually_exclusive_group()
    invocation.add_argument("--authorize-live", help="Operator-approved manifest pin.")
    invocation.add_argument(
        "--show-live-pin",
        action="store_true",
        help="Review and print a live manifest pin; do not run.",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        manifest = load_json(args.manifest)
        if args.show_live_pin:
            validate_manifest(manifest)
            require(manifest["execution_mode"] == "live", "Only live manifests have approval pins.")
            print(
                json.dumps(
                    {"manifest": manifest, "approval_pin": live_approval_pin(manifest)}, indent=2
                )
            )
            return 0
        result = execute_trial(manifest, authorize_live=args.authorize_live)
    except (
        TrialFailure,
        json.JSONDecodeError,
        jsonschema.ValidationError,
        jsonschema.SchemaError,
        yaml.YAMLError,
    ) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    rendered = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
