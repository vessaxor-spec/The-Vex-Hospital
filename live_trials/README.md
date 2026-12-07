# Behavioral Trial Harness

Vex Hospital uses this harness to execute provider-neutral behavioral trials through registered adapters.

## Current V1.2A boundary

V1.2A implements the execution harness and mock adapters used by CI.

**No real provider adapter is registered yet.**

Therefore V1.2A does not claim live Claude, Codex, Hermes, OpenClaw, Grok, or other provider validation.

## Safety model

Every checked-in trial manifest must be:

- synthetic only
- mock execution
- isolated in a temporary workspace
- free of external side effects
- explicit about network policy
- bounded by timeout, request, tool-action, and cost limits

Live execution is fail-closed.

A future live adapter must:

- be explicitly registered as live-capable
- not be test-only
- declare whether it requires network access
- declare the credential environment names it needs
- receive explicit per-run operator authorization
- receive only the declared credential environment variables
- return a behavioral run that passes the existing Hospital evaluator

## Credential isolation

Credential values are never stored in trial manifests or the adapter registry.

The runner passes only declared credential variables in the reserved `VEX_` namespace. The worker starts with isolated Python and imports adapters from the trusted repository registry; it does not accept a module name or command on its command line.

Unrelated host environment variables are not forwarded to the adapter subprocess.

## Important limitation

The V1.2A subprocess boundary is not an operating-system security sandbox.

Repository adapter code is trusted Hospital code. A future live adapter still requires code review and provider-specific threat analysis before registration.

## Example

The checked-in mock manifest can be run with:

`python scripts/run_live_trial.py live_trials/manifests/TRIAL-EVAL-001-MOCK.json`

The result reports only the trial summary and usage. The full adapter trace is evaluated in a temporary workspace and is not published by default.

## Scoped operator approval

For a future registered live adapter, use `--show-live-pin` to print the
validated manifest and its pin without starting an adapter. Review the named
disposable client, baseline and candidate digests, single treatment,
rollback, verification plan digest, and budgets. Supply the pin from that
review using `--authorize-live`. Do not compute a new pin automatically
and use it as approval. A changed manifest requires a new review. The
runner does not pass the pin into the client or adapter.

The pin is a change detector, **not** a signature, credential, or replay
protector. This flow assumes a trusted operator controls runner invocation.
A service accepting external submissions would require authenticated,
single-use approval stored outside the client. A pinned manifest does not
prove the treatment was applied: an eligible adapter must check the actual
client/config before acting and produce separately verified evidence.
No live adapter is enabled by this change.
