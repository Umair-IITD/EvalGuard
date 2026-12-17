# EvalGuard private task author notes

## Phase 3++ self-contained reproduction

Run from the repository root in PowerShell. VM transport is constructed but actual connection, isolation and provider preflight remain unverified; no live trials or final freeze are authorized. The trusted plain-Docker path is authoritative; secure Harbor-managed grading remains unverified.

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

No cached evalguard-phase2:local tag is assumed. The pull obtains the pinned base and needs network; application containers run offline. Inspect and pass the actual local immutable image ID. solve.sh is applied in a fresh original container, never to frozen source.

Full mode executes469required subcases. Staged mode uses8-case batches/four workers and can stop on a genuine requirement failure; reward1still requires469/469. A filter creates diagnostic scope, including prerequisites, and can never award authoritative success. Default timeout30seconds. Read results.json: authoritative=true plus status success/failure and benchmark_reward1/0 is a valid score. Invalid/unresolved is excluded; reward.txt0 alone is not a valid model failure. Diagnostic selected success uses diagnostic_reward.txt while reward.txt stays0. CLI exit0 alone is not benchmark success. Expect baseline main failure with clean-control success and reference469/469; retain actual receipts.

Fresh private adversary reproduction: `python -B scripts/reproduce_probes.py --destination "$run/adversaries" --image $img --probe shortcut --probe B03`. Offline harness checks: `python -B scripts/check_calibration_harness.py --out "$run/harness-regressions.json"`. Synthetic-only lifecycle: `python -B scripts/run_calibration.py --dry-run "$run/synthetic"`.

`export_submission.py --destination <fresh-external-directory>` creates a PRIVATE operator package including solution, tests and expected outputs; never expose it to a solver. `export_solver_bundle.py` separately exports exactly18public files. Both require a new directory outside this authoring repository. See [VM harness requirements](../../docs/VM_SOLVER_HARNESS.md) and [submission allowlist](../../quality_control/SUBMISSION_ALLOWLIST.md). License pending; no publication or new grant.

Status: **prototype — Phase 3+ remediation; solver preflight blocked**.

Original synthetic task and fixtures; no third-party task code or confidential data. License pending author selection. This author README is not copied into the image.

Public solver material is instruction.md plus the original environment/starter README, evalguard package and data explicitly copied by the frozen Dockerfile. solution/, tests/, author scripts/evidence and agent memory remain private. The frozen starter has not been repaired or overwritten.

The reference is solution/reference/evalguard; solution/solve.sh uses a script-relative payload and replaces only the package in an explicit/default workspace. Actual trusted application uses fresh original containers, checks shell execution/stale-file removal, and extracts only repaired package files. No repaired image overwrites the baseline tag or embeds hidden tests.

Authoritative grading runs on the trusted host using Python3 and Docker, optionally through tests/test.sh with host Bash. From the repository root:

```sh
python -B scripts/phase3_validation.py --solution tasks/eval-comparability-repair/solution --destination quality_control/phase3/solved-new/evalguard --receipt quality_control/phase3/solved-new/apply.json
bash tasks/eval-comparability-repair/tests/test.sh --package quality_control/phase3/solved-new/evalguard --evidence quality_control/phase3/reference-new --timeout 30
```

Use new destination/evidence directories. The tests/test.sh wrapper is NOT a secure drop-in Harbor in-container verifier; never give candidate code a Docker socket or access to trusted tests/expectations/reward. Harbor schema1.4 parses on installed0.28.0, but separate-mode authority and conventional artifact transfer remain unproven. The explicit plain-Docker equivalent is authoritative. Applications run offline with UID1000, no mounts/network/capabilities, one CPU,512MiB and64PIDs. Transfer/output/time bounds are tested; writable-layer disk quota is not established.

Private full-suite/mutation/isolation results: ../../quality_control/PHASE3_VALIDATION.md. Requirement mappings: ../../quality_control/ACCEPTANCE_MATRIX.md. Review findings/resolutions: ../../quality_control/PHASE3_REVIEW.md. Initial timing-failed suites are preserved, not promoted to valid reference gates. No independent model calibration has run. Await author review before Phase4; provenance/license and uncommitted hash checkpoint limitations are disclosed in the root report.

Final corrected full-suite gates: baseline-2 and baseline-3 each reward0,406/467; reference-2 and reference-3 each reward1,467/467; no infrastructure errors or timeouts. All18 frozen public files and contract remain unchanged. See quality_control/PHASE3_VALIDATION.md from the repository root for exact receipts, source revisions, elapsed time and limitations. Stop at Phase3; Phase4 calibration needs review and explicit approval.

## Phase 3+ remediation supersedes the historical Phase 3 gate

Current required suite469=56valid+413invalid; old467-case receipts remain historical. Supplied author-side patch and narrow reviewed freeze/provenance fixes are recorded under quality_control/phase3_remediation. The original public18-file environment is unchanged. See REMEDIATION_REPORT.md there for actual full/staged runtime results and precise remaining blockers.

A user-authorized pinned Linux Codex0.177.4 harness runs version/help, but its explicit harmless sandbox shell fails before execution with Bubblewrap namespace-permission denial under required unprivileged Docker controls. No device authentication or provider request occurred. Solver transport/isolation is not verified; no sandbox/privilege/sysctl bypass was attempted. Final-freeze and live calibration remain blocked pending a supported isolated execution environment and successful real preflight.

The new grader defaults30seconds, separates diagnostic_reward.txt from authoritative reward.txt, and requires exact full469-case coverage for success. Staged failure can stop after genuine executed failure, never claim remaining cases passed. Use immutable grading image and fresh evidence directories. Plain-Docker storage is a monitored policy, not a verified writable-layer hard quota. License remains pending author selection; no public license grant is implied.

Phase3+ actual final results: baseline-a/b each reward0 after3/8passing cases (469required); oracle-a full and oracle-b staged-complete each469/469, reward1. Fresh targeted probes and independent review are complete. Eight runtime categories pass; solver transport/isolation remain unverified and final freeze is withheld. See [remediation report](../../quality_control/phase3_remediation/REMEDIATION_REPORT.md). Phase4 remains blocked; no calibration was run.
