# Phase 4 failure analysis

There were five valid independent Codex attempts and five authoritative successes. Every candidate passed all 469 required cases. Genuine model failures: 0. Infrastructure-invalid: 0. Unresolved: 0. Failed assertions: 0. No failed candidate requirement, expected/observed discrepancy or source defect exists in these measured results, so no failure root cause is inferred. No diagnostic reruns or candidate repair was performed.

Observed pass@1=100% and pass@3=100%; Wilson 95% interval 56.55-100%. This sample does not demonstrate the intended below 40% pass rate for gpt-6.2-sol/medium with Codex 0.177.4 and 600 seconds. The five-attempt sample is small, and the exact provider model snapshot is unavailable. No causal explanation of high performance was experimentally isolated. No requirements, hidden tests, goldens, timeouts or policies were adjusted to reduce the measured rate.

All five runs started from the exact 18 public files and received no previous-trial candidate, grader feedback, private reference, hidden tests or author memory through the transport. Exact identities, independent sessions and authoritative case/reward records are linked in [trial_manifest.json](trial_manifest.json) and [model_summary.json](model_summary.json). Detailed lifecycle/independent review is in ../quality_control/phase3_remediation/final-runtime-20261216T182137Z/.

Secure plain-Docker grading is the authority used; secure Harbor-managed grading remains unverified. Resource/isolation claims cover observed and enforced controls, not universal kernel-exploit immunity. No verified writable-layer hard quota is claimed. No additional solver experiment, difficulty modification or Phase 5 packaging was performed.
