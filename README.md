# EvalGuard v1.0

EvalGuard is an original terminal-native benchmark and evaluation framework for autonomous coding agents. It evaluates an LLM-powered agent’s ability to repair a defective model-evaluation reconciliation application. The application uses existing scores and runs deterministically offline. The executable task, trusted behavioral grader and binary rewards support agent evaluation and future RL-environment research. The evidence covers evaluation runs only.

The repair combines dataset compatibility, repeated and contradictory deliveries, exact scoring-policy matching, coverage, and input and output preservation. [Engineering contract](docs/ENGINEERING_CONTRACT.md)

**The below-40% difficulty target was missed.** Five independent Codex trials each passed 469/469 cases. Observed pass@1 and pass@3 were 100%, with a Wilson 95% interval of 56.55%–100%. The tested configuration was Codex CLI 0.177.4, requested alias gpt-6.2-sol, medium effort and 600 seconds. The exact provider snapshot is unavailable. [Results](docs/BENCHMARK_RESULTS.md)

Fresh Windows Docker Desktop reproduction passed. The baseline passed 3/8 executed cases and earned reward 0. The actual reference applied successfully and passed 469/469 with reward 1. The shortcut passed both public fixtures and failed all eight unseen cases. [Fresh receipts](REPRODUCTION_VERIFICATION.json)

- Build the pinned image and reproduce the baseline and oracle without provider credentials. [Quick start](QUICKSTART.md) · [Reproduction](REPRODUCTION.md)
- Follow public export, isolated solving, bounded collection, trusted grading and aggregation. [Architecture](docs/ARCHITECTURE.md) · [Design decisions](docs/DESIGN_DECISIONS.md)
- Grade packages from an external agent or prepare a separately authorized protected Codex experiment. [Evaluation guide](docs/MODEL_EVALUATION_GUIDE.md) · [Protocol](docs/EVALUATION_PROTOCOL.md)
- Locate original receipts and the assignment checklist. [Evidence guide](docs/EVIDENCE_GUIDE.md) · [Assessment compliance](docs/ASSESSMENT_COMPLIANCE.md)

The task lives under tasks/eval-comparability-repair. Scripts provide the grader, export, reference application, transport and regressions. Evaluation holds the five trials. Quality control holds the original freeze and fresh reproduction. Provenance preserves earlier reviewer documents.

This private package contains the reference, hidden tests, expected reports and candidates. Give solvers only the approved 18-file export. License selection remains with the author. Native Linux host reproduction, secure native Harbor grading and fresh-machine live deployment remain unverified. The original deadline and time maximum were exceeded. [Security model](docs/SECURITY_MODEL.md) · [Limitations](LIMITATIONS.md) · [Provenance](PROVENANCE.md) · [Time log](PORTFOLIO_TIME_LOG.md)
