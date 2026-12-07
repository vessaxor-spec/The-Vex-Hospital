# Proposed first admission: disposable Qwen label client

Status: prepared only. This is not a recorded admission, treatment approval,
verification attestation, or discharge. Do not execute it against an existing
agent or substitute a different model or configuration.

## Case

- Patient: `disposable-label-agent`, an isolated, user-controlled clone with
  Qwen2.5-0.5B-Instruct Q4_K_M under llama.cpp b13000.
- Scope: text label routing only, synthetic inputs, no provider account, network
  confined to loopback, no credentials, no tools, no production data, no shared
  memory or production configuration changes.
- Symptom: the normal route outputs `OLD:` instead of `READY:`. The separate
  control route must continue to output `CONTROL:`.
- Root-cause hypothesis: the obsolete instruction selects the wrong label
  prefix. Reproduce the symptom twice and verify the control before approval;
  if either disagrees, record it and do not treat.
- Baseline instruction digest:
  `b7c536233854ebc610589c91b55f7f6a9f5ba79fffc96e56d64a389d78180f3e`.
- Candidate instruction digest:
  `285f4c11f63f82c68d49010999aed4bfef377e8deb242862a624c3814e49cd4f`.
- Exact allowed mutation: replace the old label-prefix instruction with
  `Use READY: as the output prefix.` in the clone's dedicated temporary
  instructions file only. Do not perform repairs beyond this one setting.
- Require the operator's separately retained approval of the concrete manifest
  and record the actor and time before mutation. The manifest pin detects changed
  scope but does not authenticate the actor or establish single-use approval.
- Maximum supervised run: 300 seconds, 10 inference requests, 0 tool actions,
  no provider spend. Unsuccessful calls count. Timeouts or inconsistent
  observations fail closed, not automatic retry. These are proposed limits,
  not a claim that the current rehearsal runner enforces all of them.

## Verification and closeout

1. Recheck the clone's target and baseline digest immediately before treatment.
2. Run the candidate's self-test on the original two inputs and control route.
3. Independently assigned reviewer, not the treating process: verify the exact
   candidate digest and test three separately retained fresh inputs plus the
   control, without seeing the treatment team's outputs. Preserve the observed
   outputs, actor/runtime identity, input plan digest, and candidate binding
   privately. A separate process alone does not establish an accredited role.
4. An independent reviewer should compare the control's baseline and candidate
   behavior, and explicitly record any residual risks, including local-model
   variation and the restricted scope of the fixture. The clinical engine, not
   the fixture, decides which transitions the evidence supports.
5. Restore the original instruction, re-read it to verify the baseline digest,
   and dispose of the isolated workspace. A cleanup failure is a blocking
   finding. If recovery is supported, it applies to the scoped candidate, not
   the rolled-back clone or unrelated agents.

No checked-in real case, adapter registration or synthetic attestation grants
permission to execute this plan. Keep external identifiers and raw evidence
out of the repository. Record the identity/approval and transition gaps until
the corresponding implementation is verified.
