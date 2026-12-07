# Local recovery rehearsal

This is an engineering rehearsal on a disposable text-agent configuration,
not an admission of a client or a Hospital discharge. It uses a real local
inference server and synthetic labels. It does not register a live adapter,
submit evidence to the Hospital evaluator, or claim production qualification.

## What it exercises

- Reproduce the same wrong output label twice before treatment. A separate
  control label must already work. An ambiguous baseline ends the run.
- Change one fixture setting in a temporary directory, then run self-tests.
- A separate verifier process reads the actual candidate setting and checks
  three held-out inputs and the unchanged control. No model grades its own work.
  Both phases still use the same local inference engine; this is not independent
  provider verification.
- Restore the original fixture setting, verify the rollback digest, and remove
  the temporary directory. Nothing is written to a patient repository.

The only accepted target is an unauthenticated, operator-started loopback
llama.cpp inference server. The script does not use a system proxy, follow
redirects, call model tools, accept client prompts, or connect to a remote
provider. The experiment is synthetic but the model outputs are observed,
not replayed. Keep the report private unless separately approved.

## Reproduce

Start a dedicated llama.cpp server bound to 127.0.0.1:18761, with the approved
fixture model alias vex-qwen-fixture. Run:

```sh
python live_trials/local_recovery_pilot.py
python -m unittest tests.test_local_recovery_pilot
```

The engineering run used llama.cpp b13000 and
Qwen2.5-0.5B-Instruct Q4_K_M from the Qwen model repository. It passed the held
out case checks after the fixture's prompt was made unambiguous. Earlier trials
correctly refused treatment because the expected baseline/control did not
reproduce. A rehearsal pass is explicitly not recorded as RECOVERED.

## Live qualification gate

1. Pin a working hosted CI candidate with the full safety checks passing.
2. Select a named, operator-controlled test client and retain a reproducible
   symptom and capability baseline. Use a disposable clone, synthetic inputs,
   no production data, no elevated permissions, and a predefined stop rule.
3. Before any mutation, approve one concrete treatment, its exact change set,
   execution and cost bounds, rollback procedure, and observer. Bind the
   approval to the specific run and candidate, not an arbitrary nonempty token.
4. Record the observed trajectory in the existing case and evidence format.
   An observer independent of the treating process must compare fresh hold-outs
   and capability/regression evidence against the baseline. Verify evidence
   integrity and provenance with the Hospital evaluator. Do not copy a
   canonical synthetic recovery trace to fill any missing event.
5. Keep the client in observation or roll back if any required gate is absent
   or fails. Publish only the bounded readiness claim that the evidence supports.

## Observation evidence

Pass the private rehearsal receipt and the digest retained by its observer
to `python live_trials/validate_local_observation.py RECEIPT --observer-sha256 DIGEST`.
The checker recomputes the receipt hash, checks the exact baseline, candidate,
held-out responses and control outputs rather than accepting a PASS flag, and
validates a private runtime observation against the Hospital evidence schema.
The synthetic flag denotes the fixture and inputs, not fabricated model output.

Treat the output as an observation only. The identity reference is not an
attestation, and hashing an incoming receipt yourself does not authenticate its
origin. This is not a transition record, proof of independent verification,
or a discharge. Keep the receipt and its digest private.
