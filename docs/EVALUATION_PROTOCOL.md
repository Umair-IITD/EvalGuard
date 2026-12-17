# Evaluation protocol

The task is eval-comparability-repair. Historical freeze ID f912a2d39b498e5c7678853db06852602444d8074f8bdca277ea7b248efc1a9d binds original source, image, public bytes, exact case inventory, QC and preflight. [Freeze](../quality_control/phase3_remediation/final-freeze.json)

Each attempt starts in a fresh isolated workspace and session with equivalent public instructions and bytes. The solver budget is 600 seconds. Grading uses 30 seconds per case, four workers and batches of eight. Reward 1 requires completion and passage of all 469 cases. A staged grade can stop on a genuine requirement failure and assign authoritative reward 0. Invalid and unresolved outcomes have no benchmark reward. Infrastructure, provider, transport and artifact failures are tracked separately. Filtered runs are diagnostic. Inspect results.json because reward.txt starts fail-closed.

For n valid attempts and c successes, pass@1 = c/n for n > 0. For n ≥ 3, pass@3 = 1 − C(n−c,3)/C(n,3). For p = c/n and z = 1.96, the Wilson interval has center (p + z²/(2n))/(1 + z²/n) and half-width z√(p(1−p)/n + z²/(4n²))/(1 + z²/n). Five successes give 56.55%–100%. The small sample and unknown provider snapshot limit comparisons.

Measure a new runtime and collect its own actual preflight and QC evidence before generating a separate freeze and manifest. Preserve the historical experiment as a closed set. Deterministic reproduction uses separate receipts and stays outside the model denominator. [Evaluation guide](MODEL_EVALUATION_GUIDE.md)
