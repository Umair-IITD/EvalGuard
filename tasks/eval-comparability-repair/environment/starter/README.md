# EvalGuard application behavior

## 1. CLI and filesystem

Working directory `/workspace`. Invoke `python -m evalguard compare --baseline RUN_ID --candidate RUN_ID --data-dir PATH --output PATH [--min-pairs N] [--min-coverage X]`. Defaults N=10, X=0.50; N is a nonnegative integer, X a finite number in [0,1]. Both run IDs must exist and differ. Reject comparisons of different dataset families (a deliberate scope restriction; do not match unrelated benchmarks). Successful command exits 0 and writes report to supplied path, creating parent directories if needed. Invalid input exits nonzero, prints a useful stderr message and does not create or overwrite output. Input files are never modified; reject output paths resolving to any input file, including aliases. Do not require exact stderr wording. No network, no new scores. All valid inputs, not only supplied examples, must work.

## 2. Input schema

Data directory contains `datasets/*.json`, `policies.json`, `runs.json`, `results.jsonl`. Read all matching manifest files (filenames carry no semantic meaning). UTF-8 JSON; reject malformed JSON, duplicate JSON object keys and nonfinite numbers. JSONL permits blank/whitespace-only lines; other lines must be objects. All specified fields required. Extra fields permitted and ignored unless inside `context` or `reference_answer`; metadata is descriptive. Nonempty string identifiers, case-sensitive, no implicit normalization. Empty dataset samples, empty results, and unused valid registry entries are legal. Validate all files/records, including unselected runs; diagnostics are restricted to selected runs. Reject duplicate manifest `(dataset_id, version)`, duplicate sample IDs in a manifest, duplicate policy `(policy_id, version)`, duplicate run IDs, unknown references, wrong field types and missing files.

Manifest example (one file):
```json
{"dataset_id":"reasoning-bench","version":"v1","samples":[{"sample_id":"q001","prompt":"What is 2 + 2?","reference_answer":"4","context":{},"metadata":{"category":"arithmetic"}}]}
```
`prompt` string, `reference_answer` any valid JSON value, `context` object, `metadata` object. Fingerprint = SHA-256 of UTF-8 encoding of JSON object containing exactly `prompt`, `reference_answer`, `context`, serialized with Python-equivalent `sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False`. Array order and string whitespace significant; object key order irrelevant; no semantic normalization. Ignore descriptive metadata and manifest version. Matching requires same family, sample ID and content fingerprint. An equivalent implementation may compare canonical content directly.

`policies.json`:
```json
{"policies":[{"policy_id":"exact-match","version":"1"},{"policy_id":"normalized-match","version":"1"}]}
```
Exact compatibility iff `(policy_id, version)` equal. No rescoring or policy equivalence inference.

`runs.json`:
```json
{"runs":[{"run_id":"run-001","model_id":"model-a","dataset_id":"reasoning-bench","dataset_version":"v1","policy_id":"exact-match","policy_version":"1"},{"run_id":"run-002","model_id":"model-b","dataset_id":"reasoning-bench","dataset_version":"v2","policy_id":"exact-match","policy_version":"1"}]}
```
All six fields are nonempty strings. A run has one dataset version and one scoring policy. Compare explicitly selected run IDs, not model IDs. Same model may have multiple runs; no implicit aggregation.

`results.jsonl` example:
```json
{"run_id":"run-001","sample_id":"q001","attempt":1,"status":"infrastructure_error","score":null}
{"run_id":"run-001","sample_id":"q001","attempt":2,"status":"completed","score":0}
{"run_id":"run-001","sample_id":"q001","attempt":3,"status":"completed","score":1}
```
Identity `(run_id,sample_id,attempt)`; attempt positive integer, not bool. Status exactly `completed`, `infrastructure_error`, `pending`. Completed score integer 0 or 1, not bool or float; other statuses score null. Sample must belong to the run's manifest. Upstream classifies model-budget exhaustion as completed failure; infrastructure outage as infrastructure_error. No inference from logs. Missing attempts and gaps in attempt numbers are legal.

## 3. Reconciliation and diagnostics

For each attempt identity consider distinct `(status,score)` pairs after validation. Extra ignored fields do not affect identity/equivalence. Each repeated identical pair contributes one extra duplicate beyond its first occurrence, even within a conflicting identity. If two or more distinct pairs exist, quarantine entire attempt identity and count exactly one conflict. This includes pending/completed contradictions: input is a snapshot of attempt outcomes, not a lifecycle event stream. Do not resolve by arrival order. Among remaining attempts select completed record with smallest numeric attempt number per `(run_id,sample_id)`. A quarantined earlier attempt does not prevent selecting a later eligible completion. Never select highest score or latest success. Non-conflicting infrastructure_error/pending attempts counted once per identity, regardless of whether a later completion exists. Diagnostics aggregate only the two selected runs. Missing valid result is not a zero score. No order dependence.

## 4. Metrics and exclusions

Standalone per run: dataset_samples = manifest size; valid_samples = samples with eligible completed attempt; accuracy = sum of eligible scores / valid_samples; completion_coverage = valid_samples / dataset_samples. Zero denominator -> JSON null.

For each ID in union of the selected manifests classify exactly once, in this precedence:
1. `absent_from_baseline` if absent in baseline; `absent_from_candidate` if absent in candidate.
2. `content_mismatch` if canonical evaluation content differs.
3. `policy_mismatch` if run scoring policies differ.
4. `missing_valid_result` if either side lacks eligible completion.
5. Otherwise paired.

For P paired IDs: paired accuracies = sum of corresponding scores / P; accuracy_delta = candidate minus baseline (fraction, not percentage points); baseline/candidate paired coverage = P / respective full manifest size. Zero denominator -> null. Count transitions `both_pass` (1,1), `both_fail` (0,0), `improved` (0,1), `regressed` (1,0). Sorted paired_sample_ids. Invariants: union = paired + sum of five exclusion counts; paired = sum of transition counts; delta=(improved-regressed)/P when P>0. Status `no_overlap` if P=0; otherwise `comparable` iff P>=N and both unrounded paired coverages>=X; else `insufficient_overlap`. Thresholds are reporting defaults, not statistical significance. Keep nonzero-overlap metrics even when insufficient. Use unrounded values for threshold decisions and delta; round final numeric fractions to eight decimal places. Normalize negative zero if needed. No fabricated metrics.

## 5. Report schema and reproducibility

The report is a JSON object with exactly the following required shape. `integer` denotes a count (nonnegative); `fraction` denotes a JSON number rounded to eight decimal places or null for a zero denominator. `min_pairs` is an integer and `min_coverage` a number. The labels below are type descriptions, not literal output values.

```text
schema_version: "1.0"
baseline, candidate: {
  run_id: string, dataset_samples: integer, valid_samples: integer,
  accuracy: fraction, completion_coverage: fraction
}
comparison: {
  status: "comparable" | "insufficient_overlap" | "no_overlap",
  union_samples: integer, paired_samples: integer,
  baseline_accuracy: fraction, candidate_accuracy: fraction,
  accuracy_delta: fraction, baseline_coverage: fraction,
  candidate_coverage: fraction, min_pairs: integer, min_coverage: number,
  transitions: {both_pass: integer, both_fail: integer,
                improved: integer, regressed: integer},
  paired_sample_ids: array of strings
}
exclusions: {
  absent_from_baseline: integer, absent_from_candidate: integer,
  content_mismatch: integer, policy_mismatch: integer,
  missing_valid_result: integer
}
diagnostics: {
  duplicate_records: integer, conflicting_attempts: integer,
  infrastructure_error_attempts: integer, pending_attempts: integer
}
```

JSON keys must be sorted recursively and paired IDs sorted lexicographically. Encode as UTF-8 with deterministic bytes for equivalent inputs, including permutations of manifest files, samples, registries, JSONL rows and JSON object keys. Whitespace/indentation style is unrestricted. Do not include timestamps or absolute paths. Compute thresholds and delta before rounding, round final numeric fractions to eight decimal places, and normalize negative zero. Counts remain integers. Valid comparisons may replace an existing report; invalid input must preserve existing bytes. No exact stderr wording is required.

These rules apply to all valid inputs, including previously unseen inputs, not just examples. Evaluation data is synthetic and supplied locally. Run selection must remain isolated: extra valid runs or records for unselected runs must not affect the selected comparison or diagnostics. All source input files must remain byte-for-byte unchanged.

## Runtime

Python 3.12, Linux x86_64, CPU-only, standard library preferred; the supplied starter has no third-party runtime dependencies. From `/workspace`, use `python -m evalguard --help` or `python -m evalguard compare --help`. The supplied data directory is `/workspace/data`. No network, inference, rescoring, databases, training or frontend is needed. The existing application is to be repaired; internal organization may change and package extensibility within `/workspace/evalguard` is allowed.
