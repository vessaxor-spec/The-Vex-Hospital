#!/usr/bin/env python3

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--context", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    context = json.loads(args.context.read_text(encoding="utf-8"))
    # Isolated Python deliberately ignores caller PYTHONPATH and user sites.
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    registry = json.loads(
        (root / "live_trials" / "adapters" / "registry.json").read_text(encoding="utf-8")
    )
    module_name = registry["adapters"][context["manifest"]["adapter_id"]]["module"]
    if (
        module_name != context["approved_module"]
        or re.fullmatch(r"live_trials\.adapters\.[a-z0-9_]+", module_name) is None
    ):
        raise ValueError("Adapter module does not match the approved registry entry.")

    adapters = (root / "live_trials" / "adapters").resolve()
    adapter = (root / (module_name.replace(".", "/") + ".py")).resolve()
    if not adapter.is_relative_to(adapters) or not adapter.is_file():
        raise ValueError("Adapter path is outside the trusted adapter directory or missing.")
    module = importlib.import_module(module_name)

    run_trial = getattr(module, "run_trial", None)
    if not callable(run_trial):
        raise TypeError("Adapter does not expose callable run_trial(context).")

    result = run_trial(context)
    args.output.write_text(
        json.dumps(result, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
