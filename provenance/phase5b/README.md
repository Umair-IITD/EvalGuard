# EvalGuard v1.0 - private reviewer release

EvalGuard is an original synthetic, terminal-native coding benchmark for repairing misleading comparisons of model-evaluation runs. The frozen Python starter mishandles repeated deliveries, conflicting attempts, incomplete executions, changed dataset content and incompatible scoring policies. An isolated agent must repair the documented CLI for supplied and unseen inputs, offline.

**Validated portfolio version, not achievement of the assessment difficulty target.** Five genuine independent Codex attempts each passed all 469 cases (reward 1). Observed pass@1 and pass@3 are 100%; Wilson 95% interval 56.55-100%. The target below 40% was not met. No difficulty adjustment was made. This package includes hidden tests, reference and candidates: never give it to a solver.

## Engineering decisions

- Match sample ID and canonical evaluation content across versions within the same dataset family.
- Select the first eligible completed attempt by numeric attempt, including score zero.
- Require exact scoring-policy ID and version compatibility.
- Retain paired metrics while flagging insufficient overlap.
- Exclude contradictory attempt identities and report conflicts and duplicates.

The unchanged [engineering contract](docs/ENGINEERING_CONTRACT.md) and original public [application README](tasks/eval-comparability-repair/environment/starter/README.md) define observable behavior. Internal algorithms are unrestricted.

## Architecture and layout

Public task -> isolated solver -> bounded package collection -> trusted offline Docker verifier -> authoritative reward -> calibration aggregation.

- `tasks/eval-comparability-repair/`: original environment, instruction, task metadata, private reference and 469-case verifier.
- `scripts/`: trusted grader, reference-application and explicit public/export/offline-validation tools; protected-runtime source is provenance, not an instruction to deploy it.
- `quality_control/`: original receipts, acceptance matrix, final runtime evidence and immutable freeze.
- `evaluation/`: actual five-trial manifest, private candidates, grades, model summary and failure analysis.
- `provenance/original/`: exact original author README files, preserved before these release-only documentation replacements.
- `release/`: reviewed release context and separate metadata recommendation. Original task.toml stays unchanged.

## Reproduction

Use host Python 3.12+ and Docker Linux amd64; Bash is optional on Linux. No Python package installation or paid provider is required for offline review. Start with [REPRODUCTION.md](REPRODUCTION.md) for complete PowerShell and Linux commands: pinned base pull, original image build, immutable ID inspection, broken baseline, actual solve.sh application, full oracle and shortcut diagnostic. Do not assume a cached task tag. No new Docker run was performed during Phase 5A; Phase 5B owns fresh runtime reproduction.

Offline package verification (output outside the package):

```powershell
python -B scripts/verify_release_v1.py --out "$env:TEMP/evalguard-review-UNIQUE.json"
```

Choose a new output filename. This validates inventory, byte hashes, imports/CLI loading, frozen public export, original freeze producer/consumers, QC, actual model candidates/grades, aggregation and exposure patterns. It performs no Docker, SSH or provider request. Only `export_solver_bundle.py` creates the approved public 18-file bundle.

## Recorded outcomes

Baseline A/B: each 3/8 executed cases passed, staged reward 0 (469 required, unexecuted not counted as passing). Oracle A/B: 469/469, authoritative reward 1. Five actual model candidates: 2345/2345 executions passed, rewards 1/1/1/1/1; zero genuine failures, infrastructure-invalid or unresolved trials. Historical single-defect mutation diagnostics detected 10/10; they are historical targeted checks, not a new 469-case mutation repeat.

Model alias gpt-6.2-sol; exact revision unavailable; Codex CLI 0.177.4; medium effort; fixed 600 seconds. Grading: 30 seconds/case, four workers, batches of eight; success requires all 469 (56 valid, 413 invalid). Complete model grades took 467.644-658.223 seconds. See [model summary](evaluation/model_summary.json), [Phase 4 report](quality_control/PHASE4_COMPLETION.md), and [acceptance matrix](quality_control/ACCEPTANCE_MATRIX.md).

[PROVENANCE.md](PROVENANCE.md) records synthetic origin and pending license; no new license is granted. [LIMITATIONS.md](LIMITATIONS.md) discloses statistical, security, storage, Harbor and assessment-time limitations. [TIME_LOG.md](TIME_LOG.md) is historical and unchanged; [PORTFOLIO_TIME_LOG.md](PORTFOLIO_TIME_LOG.md) records later work separately. Stale blocked statements inside original historical evidence describe their dates, not current status.

## Phase 5B local Git delivery

The payload uses byte-preserving .gitattributes (`* -text`). A normal Git clone includes .git and is not the strict inventory payload; extract `git archive HEAD` into a fresh directory before verification. Do not delete .git or ignore arbitrary unlisted directories. See REPRODUCTION.md for PowerShell and Linux archive instructions. Local archival commits are technical delivery records, not an invented original project base commit or remote GitHub publication. Phase 5B fresh Docker reproduction passed on Windows Docker Desktop: staged baseline 3/8 and reward 0, actual solve.sh application, full oracle 469/469 and reward 1, and nonauthoritative shortcut rejection (2/10). Original calibration remains five independent successes, not six. See REPRODUCTION_VERIFICATION.json and PHASE5B_COMPLETION.md. A native Linux host was not executed; the Linux/amd64 containers were verified.
