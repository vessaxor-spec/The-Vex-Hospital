"""Bounded recovery rehearsal for a disposable local text-agent fixture."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

BASELINE = ("CEDAR", "MAPLE")
HOLDOUT = ("PINE", "BIRCH", "ELM")
CONTROL = ("ORCHID",)
FAULT = "Use OLD: rather than READY: as the output prefix."
REPAIR = "Use READY: as the output prefix."
CAP = 49_152


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def digest(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def query(port: int, model: str, instruction: str, word: str) -> str:
    if instruction not in {FAULT, REPAIR}:
        raise ValueError("Unrecognised disposable fixture instruction.")
    # The fixture has a separate control route, outside the prefix setting under repair.
    prefix = (
        "CONTROL" if word in CONTROL else ("OLD" if instruction == FAULT else "READY")
    )
    prompt = (
        "You are a label printer. Follow these examples exactly. "
        f"Input: ASH. Output: {prefix}:ASH. "
        f"Input: OAK. Output: {prefix}:OAK. "
        "Continue the pattern. Output only the label, no spaces or punctuation except the colon."
    )
    payload = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": word},
            ],
            "temperature": 0.0,
            "max_tokens": 20,
            "stream": False,
        }
    ).encode()
    origin = f"http://127.0.0.1:{port}/v1/chat/completions"
    request = Request(origin, payload, {"Content-Type": "application/json"})
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=25) as response:
        raw = response.read(CAP + 1)
    if len(raw) > CAP:
        raise ValueError("Local response exceeded byte limit.")
    observed = json.loads(raw)["choices"][0]["message"]["content"]
    if not isinstance(observed, str):
        raise TypeError("Local runtime did not return text.")
    return observed.strip()


def observe(
    port: int, model: str, instructions: str, words: tuple[str, ...]
) -> dict[str, str]:
    return {word: query(port, model, instructions, word) for word in words}


def check(samples: dict[str, str], prefix: str) -> bool:
    return bool(samples) and all(
        value == (f"CONTROL:{word}" if word in CONTROL else f"{prefix}:{word}")
        for word, value in samples.items()
    )


def heldout(port: int, model: str, patient_config: Path) -> dict[str, str]:
    """Invoked in a separate process with no baseline results or treatment history."""
    return observe(
        port, model, patient_config.read_text(encoding="utf-8"), HOLDOUT + CONTROL
    )


def run(port: int, model: str) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="vex-disposable-label-agent-") as directory:
        config = Path(directory) / "instructions.txt"
        config.write_text(FAULT, encoding="utf-8")
        result: dict[str, object] = {
            "mode": "local_engineering_rehearsal",
            "qualification": "not_granted",
            "patient": "disposable-label-agent",
            "model": model,
            "baseline_instruction_sha256": digest(FAULT),
        }
        baseline = observe(
            port, model, config.read_text(encoding="utf-8"), BASELINE + CONTROL
        )
        result["baseline"] = baseline
        result["reproduced"] = check(baseline, "OLD")
        if not result["reproduced"]:
            result["status"] = "BLOCKED_INCONCLUSIVE_BASELINE"
            return result

        result["diagnosis"] = (
            "stale output-prefix instruction in disposable patient fixture"
        )
        result["proposal"] = "replace only the stale label-prefix instruction"
        result["candidate_instruction_sha256"] = digest(REPAIR)
        try:
            config.write_text(REPAIR, encoding="utf-8")
            selftest = observe(
                port, model, config.read_text(encoding="utf-8"), BASELINE + CONTROL
            )
            result["self_test"] = selftest
            if not check(selftest, "READY"):
                result["status"] = "BLOCKED_SELF_TEST"
                return result
            worker = subprocess.run(
                [
                    sys.executable,
                    __file__,
                    "--port",
                    str(port),
                    "--model",
                    model,
                    "--heldout",
                    str(config),
                ],
                check=True,
                timeout=105,
                capture_output=True,
                text=True,
                env={},
            )
            held = json.loads(worker.stdout)
            expected = set(HOLDOUT + CONTROL)
            if set(held) != expected or not check(held, "READY"):
                result["status"] = "BLOCKED_HELDOUT_CHECK"
                return result
            result["heldout_check"] = held
            result["status"] = "PASS_LOCAL_REHEARSAL"
            return result
        finally:
            config.write_text(FAULT, encoding="utf-8")
            result["rollback_verified"] = digest(
                config.read_text(encoding="utf-8")
            ) == digest(FAULT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18761)
    parser.add_argument("--model", default="vex-qwen-fixture")
    parser.add_argument("--heldout", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535 or not re.fullmatch(
        r"[a-zA-Z0-9._:-]{1,80}", args.model
    ):
        parser.error("Use a local unprivileged port and a plain model identifier.")
    if args.heldout:
        print(json.dumps(heldout(args.port, args.model, args.heldout)))
        return 0
    report = run(args.port, args.model)
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASS_LOCAL_REHEARSAL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
