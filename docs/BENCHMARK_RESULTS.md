# Benchmark results

**The below-40% difficulty target was missed. Observed pass@1 was 100%.**

| Evidence | Actual outcome |
|---|---|
| Historical baseline A/B | Each 3/8 executed passed, main failed and clean passed, authoritative reward 0 |
| Historical oracle A/B | Each 469/469, authoritative reward 1 |
| Historical targeted mutations | 10/10 detected |
| Historical model trials | 5 valid, 5 successful, 0 genuine failures, 0 invalid, 0 unresolved |
| Model case executions | 2345/2345 passed |
| Fresh Phase 5B baseline | 3/8 executed passed, authoritative reward 0 |
| Fresh reference application | Actual solve.sh exit 0, stale module removed, nine package hashes match |
| Fresh oracle | 469/469, authoritative reward 1, 531.135 seconds |
| Fresh shortcut | 2/10 passed, both public passed, eight unseen failed, diagnostic reward 0 |

The inventory contains 56 valid and 413 invalid-input cases. Historical trials used Codex CLI 0.177.4, requested gpt-6.2-sol, medium effort and 600 seconds. Pass@1 and pass@3 were 100%, with Wilson 95% interval 56.55%–100%. The exact provider snapshot is unavailable. This is a five-attempt sample for one configuration.

The fresh deterministic reproduction used Windows Docker Desktop and a different Linux/amd64 image. It is outside the model denominator. [Calibration summary](../evaluation/model_summary.json) · [Historical mutation results](../quality_control/phase3/mutation-results.json) · [Fresh receipts](../REPRODUCTION_VERIFICATION.json)
