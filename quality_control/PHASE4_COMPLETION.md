# EvalGuard Phase 4 completion

Completed final protected runtime verification, legitimate producer-generated freeze and five genuine independent sequential calibration attempts. All five are authoritative successes; no benchmark, reference, expected report, verifier or grading semantics changed.

## Measured results

Attempted 5; valid comparable 5; successes 5; genuine failures 0; infrastructure-invalid 0; unresolved 0. Pass@1=100%; pass@3=100% using existing calibration aggregation. Wilson 95% interval 56.55-100% (z=1.959963984540054). Small sample; exact provider snapshot unavailable. The intended below 40% pass-rate target was not observed; no tests or requirements were adjusted.

| Attempt / actual run ID | Protected-run call seconds | Grader seconds | Lifecycle seconds | Passed / required | Reward |
|---|---:|---:|---:|---|---:|
| 1 / `codex-3717c0a23db3493798d4e98d51e4b60a` | 267.187 | 658.223 | 953.720 | 469/469 | 1 |
| 2 / `codex-f23c9d4c209440f0a2fa9405941b0436` | 205.756 | 654.148 | 905.558 | 469/469 | 1 |
| 3 / `codex-aeb0f7080cfd4a69916aad5dfbf98097` | 285.462 | 535.271 | 891.221 | 469/469 | 1 |
| 4 / `codex-99298752ff2b4fdea84005b8401ab2ce` | 254.114 | 549.988 | 868.917 | 469/469 | 1 |
| 5 / `codex-8a800873747e4e97a798c77b369c9ccb` | 218.231 | 467.644 | 729.124 | 469/469 | 1 |

Protected-run timing is actual SSH run-call wall time including helper overhead; token-generation-only time is not available. All solvers completed normally before the fixed 600-second deadline. All 2345 required case executions passed. No failed assertions, candidate repairs, diagnostic reruns, discarded model failures or extra attempts.

## Immutable identities and entry gates

- Freeze ID: `f912a2d39b498e5c7678853db06852602444d8074f8bdca277ea7b248efc1a9d`.
- Freeze file SHA256: `f4c724002dada69f177fb7fa04d32309e8f93768f19c5520277a94eaf2076f7f`.
- Protected service identity: `dca1b3c9008329187721ed95279cfa02f0302e06adea0ab5dce1ac280816d55e`.
- Installed config SHA256: `0c61b75df30e02d35edc072bc7a391ab0b233487b0f89e1323989f3ccc710086`.
- VM configuration/source fingerprint: `85a315ddc0088a219fe44fea590db81ea1f3239fa15ab7b04654c0eec0f8645c`.
- Public 18-file bundle fingerprint: `47af6a683f438e986bae43e0b2bdd41d65d32328da0955f93d596ffae22ad41f`.
- Grading image: `sha256:ce466ec2af4d7e56f4d0b52cc5b3c95e4d1fd8357243e28cbfcb32dbdf74d79a`.

Final actual harmless preflight passed 17/17, synthetic=false, 22 actual exit code 0 command receipts, three distinct authenticated harmless requests. Two distinct populated worker cgroups returned equal 32-row mount inventories with canonical SHA256 8eb6ccdfed1a7c2d5776834d36d9d8df6674f87d3ada5d30839106f0868be7d3. Fixed nonroot UID 1001, pinned protected Python 3.12.16/Codex 0.177.4, native permission/credential/socket denial, shell DNS/external-connect denial, provider transport, seeded previous-session denial, exact transfer, bounded artifacts, protected termination and both cleanups passed. Detailed earlier systemd/interrupted-SSH evidence is retained, not relabeled as newly executed. The restart-time missing socket was not reproduced by the final successful protected client operations; its precise initial timing cause was not separately diagnosed.

Existing baseline A/B reward 0, oracle A/B 469/469 reward 1 and solved-c/d apply receipts were revalidated by the unchanged freeze producer. No full oracle was rerun. Actual producer exit code 0; both calibration_state consumers passed, independently repeated by native reviewer. Actual execute_trial gate path accepted the freeze and deliberately stopped before transport for its clearly labeled non-solving validation; this was not counted as a model attempt.

## Fixed actual experiment and isolation

Codex CLI 0.177.4; requested alias gpt-6.2-sol; effort medium; exact provider snapshot unavailable; fresh ephemeral workspace/home/session for each attempt; exact public instruction plus identical public runner notes; budget 600s. Trusted host coordinator used one solver followed by one grader; no overlap. Staged grading timeout 30s, workers 4, batch 8, success requires 469/469. Only bounded regular evalguard-package files were collected. Current candidate bytes, collection, manifest and grade hashes agree for all five.

All five provider IDs are distinct; fresh workspace receipts and exact public hashes preserved. No authoring repository, hidden tests, expected reports, reference code, transcript, global agent memory or Docker socket was transferred by the public-only transport. No previous-trial output/feedback or human intervention was sent. Credential contents were not read or collected. Runtime claims are based on actual probes and source-bound service enforcement, with the limitations below.

All solver cgroups were observed populated and then empty with verified protected termination. Every guest workspace cleaned; every grader worker exited 0 and its owned containers were verified absent. Final running-container inventory is empty; every trial-owned running/stopped container was independently verified absent; no cleanup marker or coordinator lock remains. Runtime/dependency/config identities agree across workspace, transfer, solver and cleanup receipts.

## Commands and evidence

Fresh evidence root: `quality_control/phase3_remediation/final-runtime-20261216T182137Z/`.

```powershell
python -B quality_control/phase3_remediation/final-runtime-20261216T182137Z/run_final_preflight.py
python -B quality_control/phase3_remediation/final-runtime-20261216T182137Z/produce_and_validate_freeze.py
python -B quality_control/phase3_remediation/final-runtime-20261216T182137Z/run_one_trial.py 01
# Repeated sequentially with 02, 03, 04, 05 after valid prior lifecycle; each actual CLI argv is retained.
python -B quality_control/phase3_remediation/final-runtime-20261216T182137Z/verify_all_trials.py
python -B scripts/calibration_protocol.py aggregate --freeze quality_control/phase3_remediation/final-freeze.json --manifest evaluation/trial_manifest.json --out evaluation/calibration-summary.json
python -B quality_control/phase3_remediation/final-runtime-20261216T182137Z/build_actual_model_summary.py
```

All commands above completed exit code 0. The freeze wrapper invoked the existing producer CLI with the supported full arguments; exact argv/stdout/stderr are in freeze-producer-command.json. Trial wrappers invoked the unchanged actual run_calibration.py CLI: full args and actual remaining portfolio reserve are in trial-command-audit-01..05/coordinator-command.json. Each SSH command, exit, stdout/stderr, deadline, duration and request hash is retained. They are actual execution, not dry-run/synthetic receipts. Grading used the existing supervised_gradeâ†’trusted_grade.grade path with the fixed settings, recording authoritative results and cleanup.

Key artifacts:

- `quality_control/phase3_remediation/final-freeze.json` (actual immutable producer result).
- Fresh root: `actual-vm-preflight.json`, `actual-two-mounts.json`, `final-runtime-summary.json`, `runtime-checks-final.json`, `freeze-validation.json`, `all-trial-lifecycle-validation.json`, resource snapshots, independent reviews and evidence receipts.
- `evaluation/trial_manifest.json`, preserved `evaluation/manifest-history/`, `evaluation/calibration-summary.json`, `evaluation/model_summary.json`, `evaluation/failure_analysis.md`.
- `evaluation/runs/<run-id>/`: reservation/runtime/workspace/transfer/solver/collection/cleanup, candidate package, grade/results.json, reward.txt, grade-supervision.json and trial.json.

## Preservation, review, time and remaining limits

Actual final preservation verifies 101/101 current source entries and 53/53 immediately preceding evidence entries unchanged, including historical TIME_LOG.md. No production runtime or frozen task source changes; new files are author-side evidence/report helpers, legitimate freeze and evaluation artifacts. Earlier failed/blocked and successful preflight receipts/manifests remain untouched; successful attempt-02 is the prior corrected receipt, and the new final receipt belongs specifically to the live-capable identity.

Independent native reviewer /root/corrected_gate_review independently verified all five complete grades, current package hashes, unique sessions, sequential windows, cleanup and existing aggregation; independently recomputed Wilson interval. No blocking findings. See fresh root INDEPENDENT_PHASE4_REVIEW.md.

Measured portfolio work: 87.11 minutes, from 2026-12-16T18:21:37Z to 2026-12-16T19:48:43.609854+00:00; closed interval is recorded in fresh root PORTFOLIO_TIME.json. The explicit 7200-second portfolio budget is separate from the closed assessment; original time records were not reset or edited. Waiting/tool execution and parallel review are included in elapsed wall time, not double-counted. Initial reading before the first captured clock and final response overhead are unmeasured.

No critical Phase 4 gate remains unresolved. Remaining limits: n=5; alias-only model identity; observed/enforced isolation is not kernel-exploit immunity; disk-space monitoring does not establish a writable-layer hard quota; secure Harbor-managed grading remains unverified and plain Docker is authoritative. Low host free RAM was observed and sequential execution maintained; no resource infrastructure failure occurred. Historical mocked branches remain explicitly labeled and were not counted as Docker/model evidence.

Stopped after Phase 4 calibration and reporting. No publication, GitHub update, license change, marketing claims, Phase 5 packaging or additional solver experiments.
