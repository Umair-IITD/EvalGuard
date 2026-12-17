# EvalGuard authoring workspace

## Phase 3++ operator reproduction

VM transport and calibration harness construction are author-side work; no VM connection or live solver trial has run. No final freeze exists. The trusted plain-Docker path is authoritative; secure Harbor-managed grading remains unverified. Read [VM provisioning and safety requirements](docs/VM_SOLVER_HARNESS.md) before future preflight. Historical Phase3/3+ results below are retained evidence, not results from a new reviewer machine.

These commands are self-contained from this repository root in PowerShell; a local task image is not assumed:

```powershell
$base = 'python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016'
docker pull --platform linux/amd64 $base
docker build --platform linux/amd64 --network none --pull=false -t evalguard-reproduction:local tasks/eval-comparability-repair/environment
$img = (docker image inspect evalguard-reproduction:local --format '{{.Id}}').Trim()
$run = Join-Path 'quality_control/reproduction' ([guid]::NewGuid().ToString('N'))
python -B scripts/trusted_grade.py --package tasks/eval-comparability-repair/environment/starter/evalguard --evidence "$run/baseline" --image $img --mode staged
python -B scripts/phase3_validation.py --solution tasks/eval-comparability-repair/solution --destination "$run/solved/evalguard" --receipt "$run/solved/apply.json" --image $img
python -B scripts/trusted_grade.py --package "$run/solved/evalguard" --evidence "$run/reference" --image $img --mode full
python -B scripts/trusted_grade.py --package tasks/eval-comparability-repair/environment/starter/evalguard --evidence "$run/clean-diagnostic" --image $img --case-filter V02-public
```

The initial pull needs network access and obtains the exact pinned base. Container application execution is offline. Use the actual inspected immutable image ID, not an assumed cached tag or historical ID. solution/solve.sh runs through phase3_validation.py in a fresh original container; it does not repair the frozen source checkout.

`full` runs469cases. `staged` stops after a genuine required failure in a fixed8-case batch; success still requires469/469. A case filter creates a nonauthoritative diagnostic with dependency closure. Defaults:30seconds per case,4workers,8case batches. Read results.json: authoritative=true and benchmark_reward1/0 establish a valid grade; invalid/unresolved means no valid model score. Diagnostic reward.txt stays0 even when diagnostic_reward.txt is1. CLI exit0 alone does not establish benchmark success. The baseline should fail main and pass clean control; the reference should pass469/469, but actual receipts are required.

Private author diagnostics: `python -B scripts/reproduce_probes.py --destination "$run/adversaries" --image $img --probe shortcut --probe B03`. Capture is not a full historical mutation repeat; the helper also checks expected diagnostic failure. Offline harness checks: `python -B scripts/check_calibration_harness.py --out "$run/harness-regressions.json"`. Synthetic dry run: `python -B scripts/run_calibration.py --dry-run "$run/synthetic"`; it makes no VM/provider/Docker call and cannot count as model evidence.

Export a PRIVATE operator package with `python -B scripts/export_submission.py --destination <fresh-external-directory>`. It includes reference/tests/expected data: never give it to a solver. Only `export_solver_bundle.py` produces the approved18-file public solver bundle. Both exporters require fresh destinations outside the authoring repository. License remains pending; no publication or license grant is authorized.

Status: **prototype — Phase 3+ remediation; solver preflight blocked**.

Original synthetic offline evaluation-reconciliation assessment, task `eval-comparability-repair`. No third-party task code or confidential data. License pending author selection.

The approved contract and frozen public starter are preserved. Authoritative documents: [engineering contract](docs/ENGINEERING_CONTRACT.md), [Phase 3 brief](docs/PHASE3_EXECUTION_BRIEF.md). The reference implementation, trusted tests and author evidence are private and must never enter future solver sessions. The public export contains the original instruction, public starter environment and public RUNNER_NOTES.md only.

The authoritative validation path is a trusted host Python verifier controlling fresh offline Docker candidate containers. Host requirements: Python 3, Docker Linux amd64 with the cached pinned Python3.12 image, and Bash for the test.sh wrapper. No runtime dependency download or paid provider is needed. Harbor0.28.0 schema/lifecycle were inspected; secure Harbor grading was not established and is not claimed.

From this repository root:

```sh
python -B scripts/phase3_validation.py --solution tasks/eval-comparability-repair/solution --destination quality_control/phase3/solved-new/evalguard --receipt quality_control/phase3/solved-new/apply.json
python -B scripts/trusted_grade.py --package quality_control/phase3/solved-new/evalguard --evidence quality_control/phase3/reference-new --timeout 30
bash tasks/eval-comparability-repair/tests/test.sh --package tasks/eval-comparability-repair/environment/starter/evalguard --evidence quality_control/phase3/baseline-new --timeout 30
```

Use fresh evidence/destination paths to preserve earlier runs. solve.sh is actually executed in a fresh original container; it is not applied to the frozen starter checkout. The host grader never imports candidate code or transfers expected outputs/tests/rewards to candidate containers. It accepts bounded regular package modules/resources, preserves original input hashes, initializes host reward to0 and writes1 only for a nonempty all-passing suite with no infrastructure errors. Resource/isolation evidence and limitations are in [Phase 3 validation](quality_control/PHASE3_VALIDATION.md), [review](quality_control/PHASE3_REVIEW.md), [Harbor lifecycle](quality_control/HARBOR_LIFECYCLE.md) and [acceptance matrix](quality_control/ACCEPTANCE_MATRIX.md).

The first eight-second full reference run returned0 from deadline failures, not numerical mismatches; it is retained as diagnostic evidence. Final complete repeats use30seconds and explicit execution-error rejection. Read the actual validation report for completed gate results; existence of configuration/files is not proof of success. Original Phase2 evidence is preserved.

The frozen baseline intentionally retains all ten approved defect groups. No independent solver trial, difficulty/pass-rate measurement, remote repository or publication has occurred. [Submission exposure allowlist](quality_control/SUBMISSION_ALLOWLIST.md), [time log](TIME_LOG.md), and [calibration plan only](docs/PHASE4_CALIBRATION_PLAN.md) define the handoff boundary. Do not mount this authoring checkout in a solver session.

Final corrected full-suite gates: baseline-2 and baseline-3 each reward0,406/467; reference-2 and reference-3 each reward1,467/467; no infrastructure errors or timeouts. All18 frozen public files and contract remain unchanged. See quality_control/PHASE3_VALIDATION.md from the repository root for exact receipts, source revisions, elapsed time and limitations. Stop at Phase3; Phase4 calibration needs review and explicit approval.

## Phase 3+ remediation supersedes the historical Phase 3 gate

Current required suite469=56valid+413invalid; old467-case receipts remain historical. Supplied author-side patch and narrow reviewed freeze/provenance fixes are recorded under quality_control/phase3_remediation. The original public18-file environment is unchanged. See REMEDIATION_REPORT.md there for actual full/staged runtime results and precise remaining blockers.

A user-authorized pinned Linux Codex0.177.4 harness runs version/help, but its explicit harmless sandbox shell fails before execution with Bubblewrap namespace-permission denial under required unprivileged Docker controls. No device authentication or provider request occurred. Solver transport/isolation is not verified; no sandbox/privilege/sysctl bypass was attempted. Final-freeze and live calibration remain blocked pending a supported isolated execution environment and successful real preflight.

The new grader defaults30seconds, separates diagnostic_reward.txt from authoritative reward.txt, and requires exact full469-case coverage for success. Staged failure can stop after genuine executed failure, never claim remaining cases passed. Use immutable grading image and fresh evidence directories. Plain-Docker storage is a monitored policy, not a verified writable-layer hard quota. License remains pending author selection; no public license grant is implied.

Phase3+ actual final results: baseline-a/b each reward0 after3/8passing cases (469required); oracle-a full and oracle-b staged-complete each469/469, reward1. Fresh default/Unicode/timeout/exit137/artifact probes and independent review are complete. Eight runtime categories pass; solver transport/isolation remain unverified, so P3-06 and P3-07 final freeze block Phase4. See [remediation report](quality_control/phase3_remediation/REMEDIATION_REPORT.md) for source identities, raw receipts and active time. No calibration was run.

### Phase 3++B VM runtime status

Author-side readiness now consumes an explicit shared VM configuration, including the supplied administrator-controlled Python3.12 path. It has passed interpreter/API/integrity and Codex version/help checks over strict SSH. This does not establish provider, credential or sandbox isolation. The protected supervisor remains an architectural blocker; run/retrieve and solver-owned termination authority fail closed. See [the protected supervisor design](docs/guest-runtime/PROTECTED_SUPERVISOR_DESIGN.md) and [operator instructions](docs/VM_SOLVER_HARNESS.md). No final freeze or live calibration has been performed.

### Phase 3++B2 implementation

The protected supervisor source now exists in [scripts/guest_runtime](scripts/guest_runtime/README.md). Actual native permission and harmless authenticated canary probes passed, while privileged supervisor deployment/cgroup cleanup remains unverified. The immutable administrator deployment package is preflight-only; no service was installed, final freeze generated or calibration run. See the B2 completion report under quality_control/phase3_remediation for actual evidence and the required approval boundary.
